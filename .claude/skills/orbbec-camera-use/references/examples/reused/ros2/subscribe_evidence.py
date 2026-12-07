#!/usr/bin/env python3
# Subscription scope must be explicit:
# the target scope must be given explicitly.
import argparse,pathlib,time,json,math,struct,re,sys,hashlib
from collections import Counter
from urllib.parse import quote

ALLOWED_TYPES=('sensor_msgs/msg/Image','sensor_msgs/msg/Imu','sensor_msgs/msg/CameraInfo','sensor_msgs/msg/PointCloud2')
TF_TYPES=('tf2_msgs/msg/TFMessage',)
SUBSCRIPTION_DEPTH = 50
IMAGE_BYTES_PER_PIXEL = {'16UC1': 2, 'mono16': 2, 'mono8': 1, '8UC1': 1, 'rgb8': 3, 'bgr8': 3}

def build_parser():
    p=argparse.ArgumentParser(
        description='Collect evidence from explicitly chosen ROS 2 topics only. No default device or namespace.')
    p.add_argument('--out',required=True,help='output directory (created)')
    p.add_argument('--seconds',type=float,default=30,help='collection duration')
    p.add_argument('--namespace',action='append',default=[],help='target namespace, e.g. /cam1 (repeatable; must be non-root)')
    p.add_argument('--topic',action='append',default=[],help='exact target topic, e.g. /cam1/color/image_raw (repeatable)')
    p.add_argument('--image-info-pair', nargs=2, action='append', default=[], metavar=('IMAGE', 'CAMERA_INFO'),
                   help='verify one explicitly named Image and CameraInfo pair by exact stamp (repeatable)')
    p.add_argument('--include-tf',action='store_true',help='also record TFMessage topics touching the target (frame ownership NOT assumed)')
    return p

def normalize_namespace(ns):
    if not ns.startswith('/'):raise ValueError('namespace must start with "/": '+ns)
    ns=ns.rstrip('/')
    if ns=='':raise ValueError('root namespace "/" is not allowed; give the camera namespace explicitly')
    if not re.fullmatch(r'(/[A-Za-z_][A-Za-z0-9_]*)+',ns):raise ValueError('invalid namespace: '+ns)
    return ns

def normalize_topic(t):
    t=t.strip()
    if not t.startswith('/') or len(t)<2 or t.endswith('/'):raise ValueError('topic must be an absolute topic name: '+t)
    if not re.fullmatch(r'(/[A-Za-z_][A-Za-z0-9_]*)+',t):raise ValueError('invalid topic: '+t)
    return t

def topic_file_stem(topic):
    """Readable, bounded, case-insensitive-filesystem-safe artifact stem."""
    readable = quote(topic.strip('/'), safe='')[:80]
    digest = hashlib.sha256(topic.encode('utf-8')).hexdigest()[:16]
    return f'{readable}-{digest}'

def select(topics_and_types,namespaces,exact,allowed,tf_namespaces=(),include_tf=False):
    """Return [(topic,type)]. TFMessage is never selected without include_tf; with it,
    only <ns>/tf(_static) of the requested namespaces or an explicitly requested topic."""
    out=[];seen=set()
    for topic,types in sorted(topics_and_types):
        if topic in seen or '/_buf_' in topic:continue
        typ=types[0] if types else None;chosen=None
        is_tf=topic.rsplit('/',1)[-1] in ('tf','tf_static')
        if is_tf:
            if include_tf and typ in TF_TYPES and (topic in exact or topic in {ns+'/tf' for ns in tf_namespaces}|{ns+'/tf_static' for ns in tf_namespaces}):
                chosen=typ
        elif topic in exact:
            chosen=typ if typ in allowed else None
        else:
            for ns in namespaces:
                if topic.startswith(ns+'/') and typ in allowed:chosen=typ;break
        if chosen:
            out.append((topic,chosen));seen.add(topic)
    return out

def qos_spec(topic):
    """Pure policy names for a topic. ROS defaults: sensor data BEST_EFFORT/VOLATILE;
    tf_static RELIABLE + TRANSIENT_LOCAL (latched); dynamic tf BEST_EFFORT + VOLATILE."""
    if topic.rsplit('/',1)[-1]=='tf_static':return {'reliability':'RELIABLE','durability':'TRANSIENT_LOCAL'}
    if topic.rsplit('/',1)[-1]=='tf':return {'reliability':'BEST_EFFORT','durability':'VOLATILE'}
    return {'reliability':'BEST_EFFORT','durability':'VOLATILE'}

def assess_status(exact_requested,selected,stats):
    """Pure: incomplete unless every exact topic was selected and every selected topic got >0 messages."""
    missing=[t for t in sorted(exact_requested) if t not in {x for x,_ in selected}]
    empty=[t for t in sorted(stats) if stats[t].get('count',0)==0]
    invalid=[t for t in sorted(stats) if stats[t].get('error') or stats[t].get('status') in ('unsupported','invalid','unvalidated')]
    status='complete' if selected and stats and not missing and not empty and not invalid else 'incomplete'
    return {'status':status,'missing_requested_topics':missing,'selected_without_frames':empty,'invalid_topics':invalid,'selected_topics':len(selected)}

def depth16_stats(raw,np,endian,width,height,step):
    """16-bit depth: validate step/len, remove row padding, then stats. Returns (stats|None, error)."""
    if width<=0 or height<=0:return None,'non-positive image dimensions'
    if step<width*2:return None,'step %d < width*2 (%d)'%(step,width*2)
    if len(raw)<step*height or len(raw)>step*height:return None,'payload %d != step*height %d'%(len(raw),step*height)
    d=np.ndarray((height,width),dtype='>u2' if endian else '<u2',buffer=raw,strides=(step,2))
    return {'dtype':(endian and 'uint16_be') or 'uint16','minimum':int(d.min()),'maximum':int(d.max()),'valid_ratio':float(np.mean(d>0)),'row_padding_bytes':step-width*2},None

def parse_pointcloud2(raw,fields,width,height,point_step,row_step,endian):
    """Only x/y/z float32 count1 and optional rgb/rgba float32|uint32 count1. Returns (valid|None,error)."""
    fmap={f['name']:f for f in fields}
    if min(width,height,point_step,row_step)<=0:return None,'non-positive cloud layout'
    if len(fmap)!=len(fields):return None,'duplicate cloud field names'
    for k in ('x','y','z'):
        f=fmap.get(k)
        if not f or f['datatype']!=7 or f['count']!=1:return None,'field %s must be FLOAT32 count1'%k
        if f['offset']<0 or f['offset']+4>point_step:return None,'field %s offset beyond point_step'%k
    cf=fmap.get('rgb') or fmap.get('rgba')
    if cf is not None:
        if cf['datatype'] not in (7,6) or cf['count']!=1:return None,'color field must be FLOAT32/UINT32 count1'
        if cf['offset']<0 or cf['offset']+4>point_step:return None,'color field offset beyond point_step'
    if row_step<width*point_step:return None,'row_step %d < width*point_step %d'%(row_step,width*point_step)
    if len(raw)!=row_step*height:return None,'payload %d != row_step*height %d'%(len(raw),row_step*height)
    end='>' if endian else '<';valid=[]
    for y in range(height):
        for x in range(width):
            base=y*row_step+x*point_step
            xyz=[struct.unpack_from(end+'f',raw,base+fmap[k]['offset'])[0] for k in ('x','y','z')]
            if all(math.isfinite(v) for v in xyz):
                if cf is None:rgb=0
                else:
                    rgb=struct.unpack_from(end+'I',raw,base+cf['offset'])[0]
                valid.append((*xyz,(rgb>>16)&255,(rgb>>8)&255,rgb&255))
    return {'valid':valid,'points':width*height,'has_color':cf is not None},None

class ImageInfoPair:
    """Track metadata from a publisher that stamps both messages at acquisition."""

    def __init__(self, image_topic, info_topic):
        self.image_topic = image_topic
        self.info_topic = info_topic
        self.pending = ({}, {})
        self.recent = ({}, {})
        self.observed = [0, 0]
        self.invalid = Counter()
        self.matched = 0
        self.valid = 0
        self.first_valid = None

    def observe(self, side, message):
        self.observed[side] += 1
        stamp = (message.header.stamp.sec, message.header.stamp.nanosec)
        frame = message.header.frame_id
        size = (message.width, message.height)
        payload = None
        if side == 0:
            payload = (message.encoding, message.step, len(message.data))

        mine, other = self.pending[side], self.pending[1 - side]
        recent = self.recent[side]
        if stamp in recent:
            self.invalid['duplicate_stamp'] += 1
            return
        recent[stamp] = None
        if len(recent) > SUBSCRIPTION_DEPTH:
            recent.pop(next(iter(recent)))
        counterpart = other.pop(stamp, None)
        if counterpart is None:
            mine[stamp] = (frame, size, payload)
            if len(mine) > SUBSCRIPTION_DEPTH:
                mine.pop(next(iter(mine)))
            return

        self.matched += 1
        other_frame, other_size, other_payload = counterpart
        encoding, step, size_bytes = payload if payload is not None else other_payload
        width, height = size
        if not frame or frame != other_frame:
            self.invalid['optical_frame'] += 1
        elif size != other_size or min(width, height) <= 0:
            self.invalid['dimensions'] += 1
        elif step < width * IMAGE_BYTES_PER_PIXEL.get(encoding, 1) or size_bytes != height * step:
            self.invalid['image_payload'] += 1
        else:
            self.valid += 1
            if self.first_valid is None:
                self.first_valid = {'stamp_ns': stamp[0] * 10**9 + stamp[1], 'frame_id': frame,
                                    'width': width, 'height': height, 'encoding': encoding,
                                    'step': step, 'bytes': size_bytes}

    def report(self):
        return {'image': self.image_topic, 'camera_info': self.info_topic,
                'image_messages': self.observed[0], 'camera_info_messages': self.observed[1],
                'unpaired_images': self.observed[0] - self.matched,
                'unpaired_camera_info': self.observed[1] - self.matched,
                'matched_exact_stamps': self.matched, 'valid_exact_pairs': self.valid,
                'invalid': dict(self.invalid),
                'first_valid_pair': self.first_valid,
                'status': 'complete' if self.valid and not self.invalid else 'incomplete'}


def collect(a,platform):
    np,rclpy,QoSProfile,ReliabilityPolicy,DurabilityPolicy,serialize_message,get_message,message_to_ordereddict=platform
    out=pathlib.Path(a.out);out.mkdir(parents=True,exist_ok=True)
    stats={};subscriptions=[];selected=[];node=None;timestamps=None;started=time.monotonic()
    pairs = [ImageInfoPair(*names) for names in getattr(a, 'image_info_pair', ())]
    bindings = {}
    for pair in pairs:
        bindings[(pair.image_topic, 'sensor_msgs/msg/Image')] = (pair, 0)
        bindings[(pair.info_topic, 'sensor_msgs/msg/CameraInfo')] = (pair, 1)
    try:
        rclpy.init()
        node=rclpy.create_node('gemini_evidence_subscriber')
        timestamps=(out/'timestamps.csv').open('w');timestamps.write('topic,stamp_ns,arrival_monotonic,frame_id\n')
        def save():
            report_status=assess_status(a.topic,[(t,s['type']) for t,s in stats.items()],stats)
            report = {'duration_seconds':time.monotonic()-started,'scope':{'namespace':a.namespace,'topic':a.topic,'include_tf':a.include_tf},'tf_note':'TF recorded only when --include-tf; frame ownership must be checked by the user','status':report_status['status'],'selection':report_status,'topics':stats}
            if pairs:
                report['image_info_pairs'] = [pair.report() for pair in pairs]
                if any(pair['status'] == 'incomplete' for pair in report['image_info_pairs']):
                    report['status'] = 'incomplete'
            (out/'report.json').write_text(json.dumps(report,indent=2,default=str))
            return report
        def callback(topic,typ):
            def cb(m):
                try:
                    st=stats[topic];now=time.monotonic();st['count']+=1;st['last_arrival']=now
                    if st['count']==1:st['first_arrival']=now
                    frame_id=getattr(getattr(m,'header',None),'frame_id','')
                    if getattr(m,'header',None) is not None:
                        stamp=m.header.stamp.sec*10**9+m.header.stamp.nanosec;timestamps.write(f'{topic},{stamp},{now},{frame_id}\n');st['frame_id']=frame_id;st.setdefault('first_stamp_ns',stamp);st['last_stamp_ns']=stamp
                    binding = bindings.get((topic, typ))
                    if binding:
                        pair, side = binding
                        pair.observe(side, m)
                    if st['count']!=1:return
                    name=topic_file_stem(topic);(out/(name+'.cdr')).write_bytes(serialize_message(m));st['sample_cdr']=name+'.cdr'
                    if typ=='sensor_msgs/msg/Image':
                        raw=bytes(m.data);(out/(name+'.bin')).write_bytes(raw);st.update(width=m.width,height=m.height,encoding=m.encoding,step=m.step,bytes=len(raw),is_bigendian=m.is_bigendian,nonzero_ratio=float(np.mean(np.frombuffer(raw,dtype=np.uint8)!=0)))
                        if m.width<=0 or m.height<=0 or m.step<=0 or len(raw)!=m.step*m.height:
                            st.update(status='invalid',error='Image data length/dimensions/step mismatch');return
                        if m.encoding in ['16UC1','mono16']:
                            ds,err=depth16_stats(raw,np,bool(m.is_bigendian),m.width,m.height,m.step)
                            if err:st['status']='unsupported';st['error']=err
                            else:st.update(ds)
                        elif m.encoding in ['mono8','8UC1']:
                            if m.step<m.width:st.update(status='invalid',error='8-bit image step too small');return
                            data=np.frombuffer(raw,dtype=np.uint8).reshape(m.height,m.step)[:,:m.width]
                            with (out/(name+'.pgm')).open('wb') as f:f.write(f'P5\n{m.width} {m.height}\n255\n'.encode());f.write(data.tobytes())
                        elif m.encoding in ['rgb8','bgr8']:
                            if m.step<m.width*3:st.update(status='invalid',error='RGB step too small');return
                            data=np.frombuffer(raw,dtype=np.uint8).reshape(m.height,m.step)[:,:m.width*3].reshape(m.height,m.width,3)
                            if m.encoding=='bgr8':data=data[:,:,::-1]
                            with (out/(name+'.ppm')).open('wb') as f:f.write(f'P6\n{m.width} {m.height}\n255\n'.encode());f.write(data.tobytes())
                        else:
                            st.update(status='unvalidated',error='encoding not decoded by this checker: '+m.encoding)
                    elif typ=='sensor_msgs/msg/PointCloud2':
                        finfo=[{'name':f.name,'offset':f.offset,'datatype':f.datatype,'count':f.count} for f in m.fields]
                        st.update(width=m.width,height=m.height,point_step=m.point_step,row_step=m.row_step,is_dense=m.is_dense,fields=finfo);raw=bytes(m.data);(out/(name+'.bin')).write_bytes(raw)
                        res,err=parse_pointcloud2(raw,finfo,m.width,m.height,m.point_step,m.row_step,bool(m.is_bigendian))
                        if err:st['status']='unsupported';st['error']=err
                        else:
                            valid=res['valid'];total=res['points']
                            st.update(points=total,finite_ratio=len(valid)/total if total else 0,valid_points=len(valid),has_color=res['has_color'])
                            if valid:
                                arr=np.asarray(valid);st.update(z_m_min=float(arr[:,2].min()),z_m_max=float(arr[:,2].max()),rgb_unique_count=len(np.unique(arr[:,3:],axis=0)))
                                with (out/(name+'.ply')).open('w') as f:
                                    f.write('ply\nformat ascii 1.0\nelement vertex '+str(len(valid))+'\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n')
                                    for row in valid:f.write('%g %g %g %d %d %d\n'%row)
                    else:
                        val=message_to_ordereddict(m);(out/(name+'.json')).write_text(json.dumps(val,indent=2,default=str));st['sample']=val
                except Exception as exc:
                    stats[topic].update(status='invalid',error=repr(exc))
            return cb
        last_discovery=0
        while time.monotonic()-started<a.seconds:
            if time.monotonic()-last_discovery>1:
                last_discovery=time.monotonic()
                selected=select(node.get_topic_names_and_types(),a.namespace,set(a.topic),ALLOWED_TYPES,a.namespace,a.include_tf)
                for topic,typ in selected:
                    if topic in stats:continue
                    spec=qos_spec(topic);st0={'type':typ,'count':0,'qos':spec}
                    q=QoSProfile(depth=SUBSCRIPTION_DEPTH,reliability=getattr(ReliabilityPolicy,spec['reliability']),durability=getattr(DurabilityPolicy,spec['durability']))
                    stats[topic]=st0;subscriptions.append(node.create_subscription(get_message(typ),topic,callback(topic,typ),q));save()
            rclpy.spin_once(node,timeout_sec=.1)
        for st in stats.values():
            st['rate_hz']=st['count']/(time.monotonic()-started)
            if st['count']>1 and st.get('last_stamp_ns',0)>st.get('first_stamp_ns',0):st['timestamp_hz']=(st['count']-1)*1e9/(st['last_stamp_ns']-st['first_stamp_ns'])
        report = save()
        summary = report['selection']
        output = {'status': report['status'], 'missing_requested_topics': summary['missing_requested_topics'],
                  'selected_without_frames': summary['selected_without_frames'],
                  'topics': {k:{f:v for f,v in s.items() if f in ['count','type','rate_hz','valid_points','has_color','rgb_unique_count','status','error']} for k,s in stats.items()}}
        if pairs:
            output['image_info_pairs'] = report['image_info_pairs']
        print(json.dumps(output, indent=2))
        return 0 if report['status']=='complete' else 3
    finally:
        for sub in subscriptions:
            try:node.destroy_subscription(sub)
            except Exception:pass
        if timestamps is not None:timestamps.close()
        if node is not None:node.destroy_node()
        rclpy.try_shutdown()

def main(argv=None):
    p=build_parser();a=p.parse_args(argv)
    try:
        a.namespace=[normalize_namespace(n) for n in a.namespace]
        a.topic=[normalize_topic(t) for t in a.topic]
        a.image_info_pair = [[normalize_topic(t) for t in pair] for pair in a.image_info_pair]
    except ValueError as e:
        p.error(str(e))
    paired_topics = [topic for pair in a.image_info_pair for topic in pair]
    if len(paired_topics) != len(set(paired_topics)):
        p.error('give distinct topics for --image-info-pair')
    a.topic = list(dict.fromkeys([*a.topic, *paired_topics]))
    if not a.namespace and not a.topic:
        p.error('give at least one --namespace or --topic (no default scope)')
    if not math.isfinite(a.seconds) or a.seconds<=0:p.error('--seconds must be finite and > 0')
    import numpy as np
    import rclpy
    from rclpy.qos import QoSProfile,ReliabilityPolicy,DurabilityPolicy
    from rclpy.serialization import serialize_message
    from rosidl_runtime_py.utilities import get_message
    from rosidl_runtime_py.convert import message_to_ordereddict
    return collect(a,(np,rclpy,QoSProfile,ReliabilityPolicy,DurabilityPolicy,serialize_message,get_message,message_to_ordereddict))

if __name__=='__main__':sys.exit(main())
