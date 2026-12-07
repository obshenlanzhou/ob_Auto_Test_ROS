#include <libobsensor/ObSensor.hpp>

#include <algorithm>
#include <charconv>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;
volatile std::sig_atomic_t interrupted = 0;
void stop_requested(int) { interrupted = 1; }
void check_interrupt() {
    if (interrupted) throw std::runtime_error("interrupted");
}

constexpr char usage[] =
    "usb_sync_primary list\n"
    "usb_sync_primary probe --camera SERIAL --camera SERIAL ...\n"
    "    [--candidate SERIAL ...] [--profile WIDTH HEIGHT FPS]\n"
    "Default profile: 640 480 30 Y16. Default candidates: all selected cameras.\n";

struct Options {
    bool list = false;
    bool help = false;
    std::vector<std::string> cameras;
    std::vector<std::string> candidates;
    int width = 640;
    int height = 480;
    int fps = 30;
};

bool safe_serial(const std::string &serial) {
    return !serial.empty() && serial.find_first_not_of(
               "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz._-") == std::string::npos
           && serial != "." && serial != ".." && serial.front() != '-';
}

int positive_integer(const std::string &value, int maximum) {
    int result = 0;
    const auto parsed = std::from_chars(value.data(), value.data() + value.size(), result);
    if (parsed.ec != std::errc{} || parsed.ptr != value.data() + value.size() || result < 1 || result > maximum)
        throw std::invalid_argument("invalid profile value: " + value);
    return result;
}

Options parse(int argc, char **argv) {
    Options options;
    if (argc < 2) throw std::invalid_argument("missing command");
    const std::string command = argv[1];
    if (argc == 2 && (command == "--help" || command == "-h")) {
        options.help = true;
        return options;
    }
    if (command == "list" && argc == 2) {
        options.list = true;
        return options;
    }
    if (command != "probe") throw std::invalid_argument("invalid command or options");
    bool explicit_profile = false;
    std::set<std::string> cameras, candidates;
    for (int i = 2; i < argc; ++i) {
        const std::string key = argv[i];
        if (key == "--profile") {
            if (explicit_profile || argc - i < 4) throw std::invalid_argument("invalid --profile arguments");
            options.width = positive_integer(argv[++i], 32768);
            options.height = positive_integer(argv[++i], 32768);
            options.fps = positive_integer(argv[++i], 1000);
            explicit_profile = true;
            continue;
        }
        if (key != "--camera" && key != "--candidate") throw std::invalid_argument("unknown option: " + key);
        if (++i == argc || !safe_serial(argv[i])) throw std::invalid_argument("invalid serial for " + key);
        auto &unique = key == "--camera" ? cameras : candidates;
        auto &ordered = key == "--camera" ? options.cameras : options.candidates;
        if (!unique.emplace(argv[i]).second) throw std::invalid_argument("repeated serial for " + key);
        ordered.emplace_back(argv[i]);
    }
    if (cameras.size() < 2) throw std::invalid_argument("at least two --camera serials are required");
    for (const auto &candidate : options.candidates) {
        if (!cameras.count(candidate)) throw std::invalid_argument("candidate is outside the selected group: " + candidate);
    }
    if (options.candidates.empty()) options.candidates = options.cameras;
    return options;
}

std::string json(const std::string &value) {
    std::ostringstream out;
    out << '"';
    for (unsigned char c : value) {
        if (c == '\\' || c == '"') out << '\\' << c;
        else if (c < 0x20) out << "\\u00" << std::hex << std::setw(2) << std::setfill('0') << int(c);
        else out << c;
    }
    out << '"';
    return out.str();
}

void write_array(std::ostream &out, const std::vector<std::string> &values) {
    out << '[';
    for (std::size_t i = 0; i < values.size(); ++i) out << (i ? "," : "") << json(values[i]);
    out << ']';
}

auto fields(const OBMultiDeviceSyncConfig &c) {
    return std::tie(c.syncMode, c.depthDelayUs, c.colorDelayUs, c.trigger2ImageDelayUs,
                    c.triggerOutEnable, c.triggerOutDelayUs, c.framesPerTrigger);
}

void config_record(const char *stage, const std::string &sn, const OBMultiDeviceSyncConfig &c) {
    std::cerr << stage << ' ' << sn << ' ' << c.syncMode << ' ' << c.depthDelayUs
              << ' ' << c.colorDelayUs << ' ' << c.trigger2ImageDelayUs << ' ' << c.triggerOutEnable
              << ' ' << c.triggerOutDelayUs << ' ' << c.framesPerTrigger << '\n';
}

struct Camera {
    std::string sn;
    std::shared_ptr<ob::Device> device;
    uint32_t sync_modes;
};

struct TrialCamera {
    const Camera &camera;
    OBMultiDeviceSyncConfig original{};
    std::unique_ptr<ob::Pipeline> pipe;
    std::shared_ptr<ob::Config> stream;
    std::optional<std::pair<uint64_t, uint64_t>> last;
    bool changed = false;
    bool attempted_start = false;
};

struct Result {
    std::string candidate;
    std::string status = "inconclusive";
    std::string reason;
    int complete_pulses = 0;
    int source_pulses = 0;
    bool cleanup_ok = true;
};

std::vector<int> observe(std::vector<TrialCamera> &cameras, const Options &options,
                         std::chrono::milliseconds duration, const std::string &phase) {
    const auto end = Clock::now() + duration;
    std::vector<int> counts(cameras.size());
    while (Clock::now() < end) {
        check_interrupt();
        for (std::size_t i = 0; i < cameras.size() && Clock::now() < end; ++i) {
            auto &cam = cameras[i];
            const auto set = cam.pipe->waitForFrameset(4);
            if (!set) continue;
            const auto frame = set->getDepthFrame();
            if (!frame) continue;
            const auto id = std::make_pair(frame->getIndex(), frame->getTimeStampUs());
            if (cam.last == id) continue;
            cam.last = id;
            const auto expected_bytes = std::size_t(options.width) * std::size_t(options.height) * 2;
            if (frame->getWidth() != uint32_t(options.width) || frame->getHeight() != uint32_t(options.height)
                || frame->getFormat() != OB_FORMAT_Y16 || frame->getDataSize() != expected_bytes)
                throw std::runtime_error("unexpected depth payload profile on " + cam.camera.sn);
            ++counts[i];
            std::cerr << "FRAME " << phase << ' ' << cam.camera.sn << ' ' << id.first << ' ' << id.second
                      << ' ' << frame->getSystemTimeStampUs() << ' ' << frame->getDataSize() << '\n';
        }
    }
    std::cerr << "WINDOW " << phase;
    for (std::size_t i = 0; i < cameras.size(); ++i) std::cerr << ' ' << cameras[i].camera.sn << '=' << counts[i];
    std::cerr << '\n';
    return counts;
}

Result trial(const std::vector<Camera> &group, const std::string &candidate, const Options &options) {
    Result result{candidate, "inconclusive", ""};
    std::vector<TrialCamera> cameras;
    cameras.reserve(group.size());
    for (const auto &camera : group) {
        if (camera.sn != candidate) cameras.push_back(TrialCamera{camera, {}, {}, {}, {}});
    }
    const auto source = std::find_if(group.begin(), group.end(), [&](const Camera &c) { return c.sn == candidate; });
    cameras.push_back(TrialCamera{*source, {}, {}, {}, {}});
    bool clean_windows = true;
    bool any_receiver = false;
    bool incomplete_nonempty_pulse = false;
    std::cerr << "CANDIDATE " << candidate << '\n';
    try {
        for (auto &cam : cameras) {
            check_interrupt();
            const auto mode = cam.camera.sn == candidate ? OB_MULTI_DEVICE_SYNC_MODE_SOFTWARE_TRIGGERING
                                                         : OB_MULTI_DEVICE_SYNC_MODE_HARDWARE_TRIGGERING;
            if (!(cam.camera.sync_modes & mode)) throw std::runtime_error("mode unsupported by " + cam.camera.sn);
            cam.original = cam.camera.device->getMultiDeviceSyncConfig();
            config_record("ORIGINAL", cam.camera.sn, cam.original);
            cam.pipe = std::make_unique<ob::Pipeline>(cam.camera.device);
            cam.stream = std::make_shared<ob::Config>();
            const auto profiles = cam.pipe->getStreamProfileList(OB_SENSOR_DEPTH);
            const auto profile = profiles->getVideoStreamProfile(options.width, options.height, OB_FORMAT_Y16, options.fps);
            if (!profile || profile->getWidth() != uint32_t(options.width) || profile->getHeight() != uint32_t(options.height)
                || profile->getFps() != uint32_t(options.fps) || profile->getFormat() != OB_FORMAT_Y16)
                throw std::runtime_error("exact depth profile unavailable on " + cam.camera.sn);
            cam.stream->enableStream(profile);
        }
        for (auto &cam : cameras) {
            check_interrupt();
            const bool is_source = cam.camera.sn == candidate;
            auto target = cam.original;
            target.syncMode = is_source ? OB_MULTI_DEVICE_SYNC_MODE_SOFTWARE_TRIGGERING
                                        : OB_MULTI_DEVICE_SYNC_MODE_HARDWARE_TRIGGERING;
            target.triggerOutEnable = is_source;
            target.framesPerTrigger = 1;
            config_record("REQUESTED", cam.camera.sn, target);
            cam.changed = true;
            cam.camera.device->setMultiDeviceSyncConfig(target);
            const auto active = cam.camera.device->getMultiDeviceSyncConfig();
            config_record("ACTIVE", cam.camera.sn, active);
            if (fields(active) != fields(target)) throw std::runtime_error("active readback mismatch on " + cam.camera.sn);
        }
        for (auto &cam : cameras) {
            check_interrupt();
            cam.attempted_start = true;
            std::cerr << "START " << cam.camera.sn << '\n';
            cam.pipe->start(cam.stream);
        }

        const auto silent = [](const auto &counts) {
            return std::all_of(counts.begin(), counts.end(), [](int count) { return count == 0; });
        };
        clean_windows = silent(observe(cameras, options, 1700ms, "before"));
        for (int pulse = 1; pulse <= 5; ++pulse) {
            check_interrupt();
            std::cerr << "PULSE " << pulse << ' ' << candidate << '\n';
            cameras.back().camera.device->triggerCapture();
            const auto counts = observe(cameras, options, 650ms, "pulse" + std::to_string(pulse));
            if (counts.back() == 1) ++result.source_pulses;
            const bool complete = std::all_of(counts.begin(), counts.end(), [](int count) { return count == 1; });
            if (complete) ++result.complete_pulses;
            else if (!silent(counts)) incomplete_nonempty_pulse = true;
            if (std::any_of(counts.begin(), counts.end(), [](int count) { return count > 1; }))
                clean_windows = false;
            if (std::any_of(counts.begin(), counts.end() - 1, [](int count) { return count != 0; }))
                any_receiver = true;
        }
        clean_windows = silent(observe(cameras, options, 900ms, "after")) && clean_windows;
    } catch (const std::exception &error) {
        std::cerr << "TRIAL_ERROR " << candidate << ' ' << error.what() << '\n';
        result.reason = error.what();
    }

    for (auto it = cameras.rbegin(); it != cameras.rend(); ++it) {
        if (it->attempted_start) {
            try {
                it->pipe->stop();
            } catch (const std::exception &error) {
                result.cleanup_ok = false;
                std::cerr << "STOP_ERROR " << it->camera.sn << ' ' << error.what() << '\n';
            }
        }
        it->pipe.reset();
    }
    for (auto &cam : cameras) {
        if (!cam.changed) continue;
        try {
            cam.camera.device->setMultiDeviceSyncConfig(cam.original);
        } catch (const std::exception &error) {
            result.cleanup_ok = false;
            std::cerr << "RESTORE_ERROR " << cam.camera.sn << ' ' << error.what() << '\n';
        }
        try {
            const auto restored = cam.camera.device->getMultiDeviceSyncConfig();
            config_record("RESTORED", cam.camera.sn, restored);
            if (fields(restored) != fields(cam.original))
                throw std::runtime_error("readback differs from original configuration");
        } catch (const std::exception &error) {
            result.cleanup_ok = false;
            std::cerr << "RESTORE_READBACK_ERROR " << cam.camera.sn << ' ' << error.what() << '\n';
        }
    }
    if (!result.cleanup_ok) result.reason = "stop or configuration restore failed";
    if (!result.reason.empty()) return result;
    if (!clean_windows) result.reason = "unexpected frames in quiet windows or multiple frames after a pulse";
    else if (result.complete_pulses >= 3 && !incomplete_nonempty_pulse) result.status = "positive";
    else if (result.source_pulses >= 3 && !any_receiver) result.status = "negative";
    else result.reason = "insufficient or partial pulse delivery";
    return result;
}

std::string metadata(const char *str) { return str ? str : ""; }
bool usb(const std::string &type) { return type.compare(0, 3, "USB") == 0; }

int list_devices(const std::shared_ptr<ob::DeviceList> &list) {
    std::ostringstream out;
    out << "{\"status\":\"ok\",\"devices\":[";
    bool first = true;
    for (uint32_t i = 0; i < list->getCount(); ++i) {
        const auto connection = metadata(list->getConnectionType(i));
        if (!usb(connection)) continue;
        out << (first ? "" : ",") << "{\"serial\":" << json(metadata(list->getSerialNumber(i)))
            << ",\"name\":" << json(metadata(list->getName(i)))
            << ",\"connection\":" << json(connection)
            << ",\"vid\":" << list->getVid(i) << ",\"pid\":" << list->getPid(i) << '}';
        first = false;
    }
    out << "]}\n";
    std::cout << out.str();
    return 0;
}

int probe(const std::shared_ptr<ob::DeviceList> &list, const Options &options) {
    std::vector<std::pair<std::string, uint32_t>> selected;
    for (const auto &sn : options.cameras) {
        check_interrupt();
        std::optional<uint32_t> match;
        for (uint32_t i = 0; i < list->getCount(); ++i) {
            if (sn != metadata(list->getSerialNumber(i))) continue;
            if (match) throw std::runtime_error("ambiguous SDK serial: " + sn);
            match = i;
        }
        if (!match || !usb(metadata(list->getConnectionType(*match))))
            throw std::runtime_error("selected USB camera not found: " + sn);
        selected.emplace_back(sn, *match);
    }
    std::vector<Camera> group;
    for (const auto &[sn, index] : selected) {
        check_interrupt();
        auto device = list->getDevice(index);
        const auto mode = device->getSupportedMultiDeviceSyncModeBitmap();
        std::cerr << "USB " << sn << ' ' << metadata(list->getConnectionType(index)) << " modes=" << mode << '\n';
        group.push_back(Camera{sn, device, mode});
    }

    std::vector<Result> results;
    for (const auto &candidate : options.candidates) {
        if (interrupted) break;
        results.push_back(trial(group, candidate, options));
        if (!results.back().cleanup_ok) break;
    }
    int positives = 0;
    std::string primary;
    bool conclusive = !interrupted && results.size() == options.candidates.size();
    for (const auto &result : results) {
        if (result.status == "inconclusive") conclusive = false;
        if (result.status != "positive") continue;
        ++positives;
        primary = result.candidate;
    }
    const bool identified = conclusive && positives == 1;
    const auto status = identified ? "identified"
                      : conclusive && positives == 0 ? "no_primary"
                      : "inconclusive";
    std::cout << "{\"status\":" << json(status) << ",\"primary\":" << (identified ? json(primary) : "null")
              << ",\"cameras\":";
    write_array(std::cout, options.cameras);
    std::cout << ",\"candidates\":";
    write_array(std::cout, options.candidates);
    std::cout << ",\"profile\":{\"width\":" << options.width << ",\"height\":" << options.height
              << ",\"fps\":" << options.fps << ",\"format\":\"Y16\"},\"interrupted\":"
              << (interrupted ? "true" : "false") << ",\"results\":[";
    for (std::size_t i = 0; i < results.size(); ++i) {
        const auto &result = results[i];
        std::cout << (i ? "," : "") << "{\"candidate\":" << json(result.candidate) << ",\"status\":" << json(result.status)
                  << ",\"complete_pulses\":" << result.complete_pulses << ",\"source_pulses\":" << result.source_pulses
                  << ",\"cleanup_ok\":" << (result.cleanup_ok ? "true" : "false")
                  << ",\"reason\":" << json(result.reason) << '}';
    }
    std::cout << "]}\n";
    return identified ? 0 : 3;
}

int main(int argc, char **argv) {
    Options options;
    try {
        options = parse(argc, argv);
    } catch (const std::invalid_argument &error) {
        std::cerr << error.what() << '\n' << usage;
        return 2;
    }
    if (options.help) {
        std::cout << usage;
        return 0;
    }
    std::signal(SIGINT, stop_requested);
    std::signal(SIGTERM, stop_requested);
    try {
        ob::Context::setLoggerSeverity(OB_LOG_SEVERITY_NONE);
        ob::Context context;
        const auto list = context.queryDeviceList();
        return options.list ? list_devices(list) : probe(list, options);
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        std::cout << "{\"status\":\"error\",\"primary\":null,\"reason\":" << json(error.what()) << "}\n";
        return 1;
    }
}
