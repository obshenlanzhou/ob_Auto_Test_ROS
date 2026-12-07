"""Bilingual camera terminology for optional lexical ranking hints."""
import hashlib
import json
import re
import unicodedata

# Each row names a single concept. Related but distinct concepts (such as
# depth scale, disparity, exposure and gain) must not be treated as aliases.
_TERMS = (
    ('固件', 'firmware'), ('设备树', 'device tree', 'devicetree'),
    ('载板', 'carrier board'), ('解串器', 'deserializer'), ('串行器', 'serializer'),
    ('时间戳', 'timestamp', 'timestamps'), ('时钟域', '时间域', 'clock domain', 'clock domains', 'time domain', 'time domains'),
    ('时间来源', '时间戳来源', '时间戳的来源', 'timestamp source', 'timestamp provenance', 'time provenance'),
    ('时间戳语义', '时间语义', 'timestamp semantics', 'time semantics'),
    ('时间同步', 'time synchronization', 'clock synchronization'),
    ('硬件同步', 'hardware sync', 'hardware synchronization'),
    ('触发', 'trigger', 'triggering'), ('脉宽', 'pulse width'),
    ('内参', 'intrinsics', 'intrinsic parameters'), ('外参', 'extrinsics', 'extrinsic parameters'),
    ('标定', 'calibration'), ('畸变', 'distortion'), ('视场角', 'field of view', 'fov'),
    ('曝光', 'exposure'), ('增益', 'gain'), ('帧率', 'frame rate', 'framerate', 'fps'),
    ('分辨率', 'resolution'), ('延迟', 'latency'), ('超时', 'timeout', 'timed out', 'timing out'),
    ('点云', 'point cloud', 'point clouds', 'pointcloud', 'pointclouds'), ('对齐', 'alignment', 'align', 'aligned'),
    ('元数据', 'metadata'), ('序列号', 'serial number', 'serial numbers', 'serial_number', 'sn'), ('枚举', 'enumerate', 'enumeration', 'enumerated', 'enumerating'),
    ('录制', '录包', 'recording'), ('回放', '重放', 'playback', 'play back', 'replay', 'replaying'),
    ('交替', 'interleave', 'interleaved', 'interleaving', 'alternating', 'alternation'),
    ('投射器', '投影器', 'projector'),
    ('预设', 'preset', 'presets'), ('加速度', 'acceleration'), ('角速度', 'angular velocity'),
    ('深度单位', 'depth units', 'depth unit'), ('毫米', 'millimeters', 'millimetres', 'mm'),
    ('深度比例', 'depth scale'), ('抽降', 'decimation'), ('深度滤波', 'depth filtering'),
    ('坐标系', 'coordinate system', 'coordinate systems', 'coordinate frame', 'coordinate frames'),
    ('带宽', 'bandwidth'), ('聚合', 'aggregation'), ('缓冲区', '缓冲', 'buffer', 'buffers'),
    ('订阅者', '订阅端', 'subscriber', 'subscribers'), ('发布者', '发布端', 'publisher', 'publishers'),
    ('以太网', '网口', 'ethernet'), ('规格书', 'datasheet', 'data sheet'),
    ('停止并重启采集', '停止再启动', 'stop and restart capture', 'stop/restart flow', 'stop/start flow', 'stop, restart and release'),
    ('录包与回放', 'rosbag recording and playback', 'rosbag录制和回放', 'recording and offline replay'),
    ('多机并行取流', '多机取流', '同时取流', '并行取流', 'concurrent camera streaming', 'concurrent streaming', 'multi-camera streaming'),
    ('qos不匹配', 'qos 不匹配', 'qos mismatch', 'incompatible qos'),
    ('多源回放', '并行读取多份记录', '多路回放', 'multi-source playback', 'concurrent playback', 'multiple recordings'),
    ('多设备同步', '多机同步', '多相机同步', 'multi-device sync', 'multi-device synchronization',
     'multi-camera sync', 'multi-camera synchronization'),
    ('帧同步', 'frame sync', 'frame synchronization'),
    ('曝光同步', 'exposure sync', 'exposure synchronization'),
    ('同步集线器', 'sync hub', 'synchronization hub'),
    ('外触发', 'external trigger', 'external-trigger', 'external triggering'),
    ('gmsl 触发', 'gmsl触发', 'gmsl trigger', 'gmsl triggering'),
    ('组播触发请求', 'group actions', 'group action request'),
    ('软件触发', 'software trigger', 'software triggering'),
    ('mipi csi-2', 'csi-2', 'csi2', 'camera serial interface 2'),
    ('csi通道', 'csi 通道', 'csi lane', 'csi lanes'),
    ('视频设备节点', '视频节点', 'video device node', 'video device nodes', 'video node', 'video nodes'),
    ('帧所有权', 'frame ownership'), ('帧生命周期', 'frame lifetime'),
    ('读回', '回读', 'readback', 'read back', 'read-back'),
    ('重新打开', '重开', 'reopen', 'reopening', 're-open'),
    ('重新连接', '重连', 'reconnect', 'reconnection', 'reconnected', 'reconnecting'),
    ('断开连接', '断线', 'disconnect', 'disconnected', 'disconnection', 'connection interruption'),
    ('热插拔', 'hotplug', 'hot plug', 'hot-plug', 'hot unplug', 'hot-unplug'),
    ('重新枚举', 're-enumerate', 're-enumeration', 'reenumeration'),
    ('设备身份', 'device identity'), ('新进程', 'new process', 'fresh process', 'separate process'),
    ('新帧', 'fresh frames', 'fresh frame'), ('退出码', 'exit code', 'exit status'),
    ('流配置', 'stream profile', 'stream profiles'),
    ('深度置信度', 'depth confidence', 'confidence data', 'confidence map', 'confidence stream'),
    ('网口 rgb-d 记录', '网口rgb-d记录', 'recorded ethernet rgb-d data', 'ethernet rgb-d recordings', 'ethernet rgb-d records'),
    ('中心像素深度', '中心像素', 'center pixel depth', 'center pixel', 'centre pixel', 'center-pixel depth'),
    ('断连记录', '中断记录', '断开记录', 'recorded disconnect', 'disconnect log', 'interruption recording'),
    ('深度图', 'depth image', 'depth images', 'depth map', 'depth maps'),
    ('滤光片', 'optical filter', 'optical filters', 'infrared filter', 'infrared filters', 'ir-filter', 'nir-pass filter', 'ir-band-pass'),
    ('脉宽调制', 'pulse width modulation', 'pulse-width modulation', 'pwm'),
    ('硬件触发', '硬触发', 'hardware trigger', 'hardware triggering', 'hardware-trigger'),
    ('光轴', 'optical axis'), ('主点', 'principal point'),
    ('轴向深度', '光轴深度', 'axial depth'), ('欧氏距离', 'euclidean distance', 'euclidean range'),
    ('反投影', 'deproject', 'deprojection', 'backprojection', 'back-projection'),
    ('行步长', '行跨度', 'row stride', 'row strides', 'row pitch'),
    ('字节序', 'byte order', 'endianness'), ('无效值', 'invalid value', 'invalid values'),
    ('坐标比例', 'coordinate scale', 'coordinate value scale'),
    ('彩色点云', 'colored point cloud', 'colored point clouds', 'coloured point cloud', 'coloured point clouds'),
    ('吞吐测量', '测量吞吐', 'throughput measurement', 'measure throughput'),
    ('吞吐', 'throughput'), ('单调时钟', 'monotonic clock'),
    ('父坐标系', '父帧', 'parent frame'), ('子坐标系', '子帧', 'child frame'),
    ('静态变换', 'static transform', 'static transforms'),
    ('服务质量', 'quality of service', 'qos'),
    ('帧号', 'frame number', 'frame numbers', 'frame index'),
    ('光学坐标系', 'optical frame', 'optical coordinate frame'),
    ('图像编码', 'image encoding', 'image encodings'),
    ('话题', 'topic', 'topics'), ('启动文件', 'launch file', 'launch files'),
    ('空工程', '空项目', '从零建工程', '从零建项目', '从空目录', 'empty project', 'blank project',
     'project from scratch', 'project from the ground up', 'from an empty directory', 'from empty directory'),
    ('接入相机', '首次接入相机', '相机首次接入', '重编整个 ros', '重编 ros', '重装 ros',
     '重新编译 ros', '重新编译ros', 'add a camera', 'adding a camera',
     'first camera integration', 'first-time camera integration', 'install the camera driver',
     'ros rebuild', 'rebuild ros', 'reinstall ros'),
    ('首次使用相机', '第一次用', 'first camera setup', 'new to orbbec', 'first time using orbbec'),
    ('离线依赖', '离线包缓存', 'offline dependencies', 'offline package cache', 'offline dependency cache'),
    ('虚拟环境', 'virtual environment'),
    ('源码构建', '从源码构建', 'build from source', 'source build'),
    ('预编译 wheel', '预编译wheel', 'prebuilt wheel', 'prebuilt wheels'),
)


def _pattern(aliases):
    def term(word):
        if word.isascii():
            return r'(?<![a-z0-9])' + re.escape(word) + r'(?![a-z0-9])'
        return re.escape(word)
    return re.compile('|'.join(term(a) for a in aliases), re.IGNORECASE)


_CONCEPTS = tuple((row, _pattern(row)) for row in _TERMS)
TERMINOLOGY_DIGEST = hashlib.sha256(json.dumps(_TERMS, ensure_ascii=False).encode()).hexdigest()


def concept_keys(text):
    """Exact phrase markers in a namespace separate from literal token postings."""
    folded = text.casefold()
    return {"@concept:" + aliases[0] for aliases, pattern in _CONCEPTS
            if any(alias in folded for alias in aliases) and pattern.search(folded)}



def query_concepts(query):
    return [(aliases, pattern) for aliases, pattern in _CONCEPTS if pattern.search(query)]


def count_concepts(text, concepts):
    # Most chunks contain none of the aliases. Fast substring checks avoid a
    # Unicode regular-expression scan on those chunks.
    return sum(1 for aliases, pattern in concepts
               if any(alias in text for alias in aliases) and pattern.search(text))


_RATE_NUMBER = r"(?<![a-z0-9_.])([0-9]+(?:\.[0-9]+)?)"
_FRAME_RATE = re.compile(
    _RATE_NUMBER + r"\s*\*?\s*(?:fps(?![a-z0-9_])|"
    r"(?:frames?|帧)\s*(?:(?:/|per)\s*(?:seconds?\b|sec\b|s\b|秒)|每秒))"
    r"|每秒\s*([0-9]+(?:\.[0-9]+)?)\s*帧", re.I)
_RATE_CONTEXT = re.compile(r"带宽|帧率|降帧|\b(?:bandwidth|frame rate|framerate|fps)\b", re.I)
_SHORT_FRAME_RATE = re.compile(_RATE_NUMBER + r"\s*帧(?=\s*(?:[?？。]?\s*$|时|下))", re.I)
_FRAME_COUNT_PREFIX = re.compile(r"(?:共|累计|采集|采样|保存|记录|丢失|丢了|抓取|读取|接收|输出)\s*(?:了|约|共)?\s*$")


def frame_rates(text, *, infer_short=False):
    """Read explicit rates, optionally allowing shorthand in a rate question."""
    text = unicodedata.normalize("NFKC", text)
    values = {match[1] or match[2] for match in _FRAME_RATE.finditer(text)}
    if infer_short and _RATE_CONTEXT.search(text):
        values.update(match[1] for match in _SHORT_FRAME_RATE.finditer(text)
                      if not _FRAME_COUNT_PREFIX.search(text[:match.start()]))
    return {value.rstrip("0").rstrip(".") if "." in value else value for value in values}
