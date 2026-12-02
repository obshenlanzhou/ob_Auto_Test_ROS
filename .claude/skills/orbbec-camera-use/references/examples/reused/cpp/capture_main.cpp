#include <cstdio>
#include <limits>
#include <libobsensor/ObSensor.hpp>
#include <libobsensor/hpp/Utils.hpp>
#include <nlohmann/json.hpp>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <mutex>
#include <thread>
#include <functional>
#include <iomanip>
#include <vector>
using json=nlohmann::json; namespace fs=std::filesystem;
std::string label(OBFrameType t) {switch(t){case OB_FRAME_COLOR:return "color";case OB_FRAME_DEPTH:return "depth";case OB_FRAME_IR_LEFT:return "ir_left";case OB_FRAME_IR_RIGHT:return "ir_right";case OB_FRAME_IR:return "ir";case OB_FRAME_ACCEL:return "accel";case OB_FRAME_GYRO:return "gyro";default:return "frame_"+std::to_string(t);}}
json profileJson(std::shared_ptr<ob::StreamProfile> p){json j={{"type",int(p->getType())},{"format",int(p->getFormat())}}; if(p->is<ob::VideoStreamProfile>()){auto v=p->as<ob::VideoStreamProfile>();j["width"]=v->getWidth();j["height"]=v->getHeight();j["fps"]=v->getFps();}else if(p->is<ob::AccelStreamProfile>()){auto a=p->as<ob::AccelStreamProfile>();j["sample_rate_enum"]=int(a->getSampleRate());j["range_enum"]=int(a->getFullScaleRange());}else if(p->is<ob::GyroStreamProfile>()){auto a=p->as<ob::GyroStreamProfile>();j["sample_rate_enum"]=int(a->getSampleRate());j["range_enum"]=int(a->getFullScaleRange());}return j;}
// count retains its existing name, but now counts validated payload only.
struct Stats {
 uint64_t received=0,count=0,invalid=0,first=0,last=0,regressions=0,duplicates=0,max_gap_us=0;
 double host_first=0,host_last=0;
 std::map<std::string,uint64_t> invalid_reasons;
 json sample;
 double span() const { return count>1 ? host_last-host_first : 0.; }
 bool complete(double seconds) const { return count>1 && span()>=seconds; }
 bool record(const std::string &error,uint64_t ts,double host) {
  received++;
  if(!error.empty()){invalid++;invalid_reasons[error]++;return false;}
  if(!count){first=ts;host_first=host;}
  else {if(ts<last)regressions++;if(ts==last)duplicates++;if(ts>=last)max_gap_us=std::max(max_gap_us,ts-last);}
  last=ts;host_last=host;count++;return true;
 }
};
std::string imageError(const void *data,size_t bytes,OBFormat format,uint32_t width,uint32_t height) {
 if(!data || bytes==0)return "empty_payload";
 size_t bpp=format==OB_FORMAT_RGB?3:format==OB_FORMAT_Y16?2:format==OB_FORMAT_Y8?1:0;
 if(!bpp)return "layout_not_validated";
 if(!width || !height || uint64_t(width)*height*bpp!=bytes)return "invalid_payload_size";
 return {};
}
bool finiteXYZ(double x,double y,double z){return std::isfinite(x)&&std::isfinite(y)&&std::isfinite(z);}
std::string payloadError(const std::shared_ptr<ob::Frame> &f) {
 if(!f)return "missing_frame";
 if(f->is<ob::AccelFrame>()){auto v=f->as<ob::AccelFrame>()->getValue();return finiteXYZ(v.x,v.y,v.z)?"":"nonfinite_imu";}
 if(f->is<ob::GyroFrame>()){auto v=f->as<ob::GyroFrame>()->getValue();return finiteXYZ(v.x,v.y,v.z)?"":"nonfinite_imu";}
 auto v=f->as<ob::VideoFrame>();
 return imageError(f->getData(),f->getDataSize(),f->getFormat(),v->getWidth(),v->getHeight());
}
json distortionJson(const OBCameraDistortion &d) {
 return {{"model",int(d.model)},{"k1",d.k1},{"k2",d.k2},{"k3",d.k3},{"k4",d.k4},{"k5",d.k5},{"k6",d.k6},{"p1",d.p1},{"p2",d.p2}};
}
template<typename T> json imuIntrinsicJson(const T &a) {
 return {{"noise_density",a.noiseDensity},{"random_walk",a.randomWalk},{"reference_temp",a.referenceTemp},
         {"bias",std::vector<double>(a.bias,a.bias+3)},{"scale_misalignment",std::vector<double>(a.scaleMisalignment,a.scaleMisalignment+9)},
         {"temp_slope",std::vector<double>(a.tempSlope,a.tempSlope+9)}};
}
json accelIntrinsicJson(const OBAccelIntrinsic &a) {auto j=imuIntrinsicJson(a);j["gravity"]=std::vector<double>(a.gravity,a.gravity+3);return j;}
std::string sensorLabel(OBSensorType t) {
 switch(t){case OB_SENSOR_COLOR:return "color";case OB_SENSOR_DEPTH:return "depth";case OB_SENSOR_IR_LEFT:return "ir_left";case OB_SENSOR_IR_RIGHT:return "ir_right";case OB_SENSOR_IR:return "ir";case OB_SENSOR_ACCEL:return "accel";case OB_SENSOR_GYRO:return "gyro";default:throw std::runtime_error("sensor type not handled by reference");}
}

static json pointCloudStats(const OBColorPoint *points, size_t count, double mmPerCoordinate) {
    if (!std::isfinite(mmPerCoordinate) || mmPerCoordinate <= 0)
        throw std::runtime_error("invalid points-frame coordinate scale");
    size_t finite = 0, valid = 0, colored = 0;
    double minZ = std::numeric_limits<double>::infinity(), maxZ = 0;
    for (size_t i = 0; i < count; ++i) {
        const auto &p = points[i];
        if (std::isfinite(p.x) && std::isfinite(p.y) && std::isfinite(p.z)) {
            ++finite;
            if (p.z > 0) {
                ++valid;
                const double z = p.z * mmPerCoordinate;
                minZ = std::min(minZ, z);
                maxZ = std::max(maxZ, z);
            }
        }
        if (p.r != p.g || p.g != p.b) ++colored;
    }
    if (!valid) throw std::runtime_error("point cloud contains no valid positive depths");
    return {{"points", count}, {"finite_ratio", double(finite) / count},
            {"positive_depth_points", valid}, {"position_value_scale_mm", mmPerCoordinate},
            {"z_range_mm", {minZ, maxZ}}, {"non_gray_points", colored},
            {"rgb_source", "real RGB color frame; SDK Align depth to color + RGB_POINT"}};
}

int main(int argc,char**argv) try {
 if(argc==2 && std::string(argv[1])=="--help"){std::cout<<"usage: gemini_capture SERIAL OUT [SECONDS=30] [group|single|groups|pointcloud]\n";return 0;}
 if(argc<3){std::cerr<<"usage: gemini_capture SERIAL OUT [SECONDS=30] [group|single|groups|pointcloud]";return 2;}
 std::string serial=argv[1],out=argv[2],mode=argc>4?argv[4]:"group";double seconds=argc>3?std::stod(argv[3]):30.;if(!std::isfinite(seconds)||seconds<=0||seconds>86400)throw std::invalid_argument("seconds must be in (0, 86400]");if(mode!="group"&&mode!="single"&&mode!="groups"&&mode!="pointcloud")throw std::invalid_argument("unknown mode");fs::create_directories(out);
 const auto reportPath = fs::path(out) / "capture.json";
 auto reservation = std::fopen(reportPath.string().c_str(), "wx");
 if (!reservation) {
     std::cerr << "Cannot create a new capture.json in " << out << ". Choose a fresh writable output directory.\n";
     return 2;
 }
 std::fclose(reservation);
 json report = {{"serial_requested", serial}, {"requested_seconds", seconds}, {"mode", mode},
                {"startup_grace_s", 15}, {"duration_clock", "host_monotonic"},
                {"count_semantics", "validated payload; received and invalid are separate"},
                {"errors", json::array()}, {"visible_devices", json::array()}, {"sensors", json::array()}};
 const char *stage = "enumerate";
 std::shared_ptr<ob::Context> ctx;
 std::shared_ptr<ob::Device> dev;
 try {
     ctx = std::make_shared<ob::Context>();
     auto list = ctx->queryDeviceList();
     for (uint32_t i = 0; i < list->getCount(); ++i)
         report["visible_devices"].push_back(list->getSerialNumber(i));
     stage = "open";
     dev = list->getDeviceBySN(serial.c_str());
     stage = "device_info";
     auto info = dev->getDeviceInfo();
     report["device"] = {{"name", info->getName()}, {"serial", info->getSerialNumber()},
                         {"firmware", info->getFirmwareVersion()}, {"pid", info->getPid()},
                         {"vid", info->getVid()}, {"connection", info->getConnectionType()}};
 } catch (const std::exception &error) {
     report["failure_stage"] = stage;
     report["errors"].push_back(error.what());
     report["success"] = false;
     std::ofstream(reportPath) << report.dump(2);
     throw;
 }
 std::map<OBSensorType,std::shared_ptr<ob::StreamProfile>> chosen;auto sensors=dev->getSensorList();
 for(uint32_t i=0;i<sensors->getCount();i++){auto st=sensors->getSensorType(i);auto ps=sensors->getSensor(i)->getStreamProfileList();json sj={{"sensor_type",int(st)},{"profiles",json::array()}};double best=-1e9;for(uint32_t k=0;k<ps->getCount();k++){auto p=ps->getProfile(k);sj["profiles"].push_back(profileJson(p));double score=-double(k)/1000; if(p->is<ob::VideoStreamProfile>()){auto v=p->as<ob::VideoStreamProfile>();score-=std::abs(int(v->getWidth())-640)/10.+std::abs(int(v->getHeight())-480)/10.+std::abs(int(v->getFps())-30);if(st==OB_SENSOR_COLOR)score+=p->getFormat()==OB_FORMAT_RGB?1000:0;else if(st==OB_SENSOR_DEPTH)score+=p->getFormat()==OB_FORMAT_Y16?1000:0;else score+=p->getFormat()==OB_FORMAT_Y8?1000:0;}if(score>best){best=score;chosen[st]=p;}}if(!chosen.count(st))throw std::runtime_error("sensor has no selectable profile");sj["selected"]=profileJson(chosen[st]);report["sensors"].push_back(sj);auto p=chosen[st];if(p->is<ob::VideoStreamProfile>()){auto v=p->as<ob::VideoStreamProfile>();auto in=v->getIntrinsic();auto d=v->getDistortion();report["calibration"][std::to_string(st)]={{"fx",in.fx},{"fy",in.fy},{"cx",in.cx},{"cy",in.cy},{"width",in.width},{"height",in.height},{"distortion",{d.k1,d.k2,d.k3,d.k4,d.k5,d.k6,d.p1,d.p2}},{"distortion_model",int(d.model)},{"distortion_parameters",distortionJson(d)}};}else if(p->is<ob::AccelStreamProfile>()){report["calibration"][std::to_string(st)]=accelIntrinsicJson(p->as<ob::AccelStreamProfile>()->getIntrinsic());}else if(p->is<ob::GyroStreamProfile>()){report["calibration"][std::to_string(st)]=imuIntrinsicJson(p->as<ob::GyroStreamProfile>()->getIntrinsic());}}
 if(chosen.count(OB_SENSOR_DEPTH)&&chosen.count(OB_SENSOR_COLOR)){auto e=chosen[OB_SENSOR_DEPTH]->getExtrinsicTo(chosen[OB_SENSOR_COLOR]);report["depth_to_color"]={{"rotation",std::vector<float>(e.rot,e.rot+9)},{"translation_mm",std::vector<float>(e.trans,e.trans+3)}};}
 std::ofstream(out+"/enumeration.json")<<report.dump(2);std::mutex mutex;std::map<std::string,Stats>stats;std::ofstream timestamps(out+"/timestamps.csv");timestamps<<std::setprecision(17)<<"stream,index,device_timestamp_us,system_timestamp_us,host_monotonic_s\n";std::ofstream imu(out+"/imu.csv");imu<<"stream,index,timestamp_us,x,y,z,temperature\n";
 auto accept=[&](std::shared_ptr<ob::Frame> f){
  std::lock_guard<std::mutex> lock(mutex);
  if(!f){report["errors"].push_back("null frame callback");return;}
  auto name=label(f->getType());auto &s=stats[name];uint64_t ts=0;std::string reason;
  try {reason=payloadError(f);if(reason.empty())ts=f->getTimeStampUs();}catch(const std::exception&){reason="payload_access_error";}
  double host=std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
  if(!s.record(reason,ts,host))return;
  try {
   timestamps<<name<<","<<f->getIndex()<<","<<ts<<","<<f->getSystemTimeStampUs()<<","<<host<<"\n";
 if(f->is<ob::AccelFrame>()){auto a=f->as<ob::AccelFrame>();auto v=a->getValue();imu<<name<<","<<f->getIndex()<<","<<ts<<","<<v.x<<","<<v.y<<","<<v.z<<","<<a->getTemperature()<<"\n";if(s.count==1)s.sample={{"unit","m/s^2"},{"xyz",{v.x,v.y,v.z}},{"temperature",a->getTemperature()}};}
 else if(f->is<ob::GyroFrame>()){auto a=f->as<ob::GyroFrame>();auto v=a->getValue();imu<<name<<","<<f->getIndex()<<","<<ts<<","<<v.x<<","<<v.y<<","<<v.z<<","<<a->getTemperature()<<"\n";if(s.count==1)s.sample={{"unit","rad/s"},{"xyz",{v.x,v.y,v.z}},{"temperature",a->getTemperature()}};}
 else if(s.count==1){std::ofstream raw(out+"/"+name+".bin",std::ios::binary);raw.write((char*)f->getData(),f->getDataSize());auto v=f->as<ob::VideoFrame>();s.sample={{"width",v->getWidth()},{"height",v->getHeight()},{"format",int(f->getFormat())},{"bytes",f->getDataSize()},{"dtype",f->getFormat()==OB_FORMAT_Y16?"uint16":"uint8"}};if(f->is<ob::DepthFrame>() && f->getFormat()==OB_FORMAT_Y16 && f->getDataSize()>0 && f->getDataSize()==v->getWidth()*v->getHeight()*2){auto d=f->as<ob::DepthFrame>();auto ptr=(uint16_t*)d->getData();size_t n=d->getDataSize()/2,valid=0;uint16_t lo=65535,hi=0;for(size_t k=0;k<n;k++)if(ptr[k]){valid++;lo=std::min(lo,ptr[k]);hi=std::max(hi,ptr[k]);}s.sample["depth_unit_mm"]=d->getValueScale();s.sample["valid_ratio"]=double(valid)/n;s.sample["range_raw"]={lo,hi};}}
  }catch(const std::exception&e){report["errors"].push_back(std::string("save ")+name+": "+e.what());}
 };
 auto callback=[&](std::shared_ptr<ob::FrameSet> fs){for(uint32_t i=0;i<fs->getCount();i++)accept(fs->getFrameByIndex(i));};auto begin=std::chrono::steady_clock::now();
 using Action=std::pair<std::function<void()>,std::function<void()>>;
 auto run=[&](const std::vector<Action>& actions,const std::vector<std::string>& names) {
  size_t started=0;
  try {
   for(const auto &a:actions){a.first();started++;}
   auto deadline=std::chrono::steady_clock::now()+std::chrono::duration<double>(seconds+15.);
   bool complete=false;
   while(std::chrono::steady_clock::now()<deadline){
    {std::lock_guard<std::mutex> guard(mutex);complete=!names.empty();for(const auto&n:names)complete=complete&&stats[n].complete(seconds);}
    if(complete)break;
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
   }
   if(!complete){std::lock_guard<std::mutex> guard(mutex);report["errors"].push_back("valid payload window timeout");}
  }catch(const std::exception&e){std::lock_guard<std::mutex> guard(mutex);report["errors"].push_back(std::string("capture: ")+e.what());}
  while(started){try{actions[--started].second();}catch(const std::exception&e){std::lock_guard<std::mutex> guard(mutex);report["errors"].push_back(std::string("stop: ")+e.what());}}
 };
 if(mode=="pointcloud"){ /* Separate invocation avoids capture/reopen transitions. */ }
 else if(mode=="single"){
  for(auto& kv:chosen){auto sensor=dev->getSensor(kv.first);run({{[&]{sensor->start(kv.second,accept);},[&]{sensor->stop();}}},{sensorLabel(kv.first)});}
 }else {
  auto vc=std::make_shared<ob::Config>(),ic=std::make_shared<ob::Config>();std::vector<std::string> video_names,imu_names;
  for(auto&kv:chosen){if(kv.first==OB_SENSOR_ACCEL||kv.first==OB_SENSOR_GYRO){ic->enableStream(kv.second);imu_names.push_back(sensorLabel(kv.first));}else{vc->enableStream(kv.second);video_names.push_back(sensorLabel(kv.first));}}
  ob::Pipeline vp(dev);std::shared_ptr<ob::Pipeline>ip;
  if(!imu_names.empty())ip=std::make_shared<ob::Pipeline>(dev);
  Action video{[&]{vp.start(vc,callback);},[&]{vp.stop();}};
  Action inertial{[&]{ip->start(ic,callback);},[&]{ip->stop();}};
  if(mode=="groups"){
   run({video},video_names);if(ip)run({inertial},imu_names);
  }else {
   std::vector<Action> actions{video};if(ip)actions.push_back(inertial);
   auto names=video_names;names.insert(names.end(),imu_names.begin(),imu_names.end());run(actions,names);
  }
 }

 double elapsed=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();report["elapsed_seconds"]=elapsed;bool good=!stats.empty() && report["errors"].empty();if(mode!="pointcloud")for(const auto&kv:chosen)if(!stats[sensorLabel(kv.first)].complete(seconds))good=false;for(auto&kv:stats){auto&s=kv.second;report["streams"][kv.first]={{"count",s.count},{"valid_count",s.count},{"received",s.received},{"invalid",s.invalid},{"invalid_reasons",s.invalid_reasons},{"valid_span_s",s.span()},{"first_host_monotonic_s",s.host_first},{"last_host_monotonic_s",s.host_last},{"timed_out",!s.complete(seconds)},{"first_timestamp_us",s.first},{"last_timestamp_us",s.last},{"timestamp_hz",s.last>s.first?double(s.count-1)*1e6/(s.last-s.first):0},{"wall_hz",s.span()>0?(s.count-1)/s.span():0},{"rate_hz",s.span()>0?(s.count-1)/s.span():0},{"regressions",s.regressions},{"duplicates",s.duplicates},{"max_gap_us",s.max_gap_us},{"sample",s.sample}};if(s.count<1)good=false;}
 std::ofstream(out+"/capture.json")<<report.dump(2);
 if(mode=="pointcloud"&&chosen.count(OB_SENSOR_DEPTH)&&chosen.count(OB_SENSOR_COLOR)) {if(chosen[OB_SENSOR_COLOR]->getFormat()!=OB_FORMAT_RGB)throw std::runtime_error("pointcloud example requires RGB color profile");auto cc=std::make_shared<ob::Config>();cc->enableStream(chosen[OB_SENSOR_DEPTH]);cc->enableStream(chosen[OB_SENSOR_COLOR]);cc->setFrameAggregateOutputMode(OB_FRAME_AGGREGATE_OUTPUT_ALL_TYPE_FRAME_REQUIRE);ob::Pipeline cp(dev);cp.enableFrameSync();cp.start(cc);std::shared_ptr<ob::FrameSet>fs;for(int i=0;i<20;i++){fs=cp.waitForFrameset(1000);if(fs&&i>3)break;}if(!fs)throw std::runtime_error("pointcloud frames timeout");ob::Align align(OB_STREAM_COLOR);ob::PointCloudFilter pc;pc.setCreatePointFormat(OB_FORMAT_RGB_POINT);auto aligned=align.process(fs);auto points=pc.process(aligned);if(!points || points->getFormat() != OB_FORMAT_RGB_POINT || !points->getDataSize() || points->getDataSize()%sizeof(OBColorPoint)) throw std::runtime_error("invalid colored-point payload");
 auto cloudStats = pointCloudStats(reinterpret_cast<const OBColorPoint *>(points->getData()),
                                  points->getDataSize() / sizeof(OBColorPoint),
                                  points->as<ob::PointsFrame>()->getPositionValueScale());
 if(!ob::PointCloudHelper::savePointcloudToPly((out+"/colored.ply").c_str(),points,true,false,0))throw std::runtime_error("PLY save failed");auto color=fs->getColorFrame();std::ofstream ppm(out+"/color.ppm",std::ios::binary);ppm<<"P6\n"<<color->getWidth()<<" "<<color->getHeight()<<"\n255\n";ppm.write((char*)color->getData(),color->getDataSize());report["pointcloud"]=cloudStats;cp.stop();}
 report["normal_stop"]=report["errors"].empty();report["success"]=(mode=="pointcloud" ? (report.contains("pointcloud") && report["pointcloud"]["positive_depth_points"].get<size_t>()>0) : (good&&stats.size()==chosen.size()));std::ofstream(out+"/capture.json")<<report.dump(2);std::cout<<report.dump(2)<<std::endl;return report["success"].get<bool>()?0:3;
}catch(const std::exception&e){std::cerr<<e.what()<<std::endl;return 1;}
