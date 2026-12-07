import argparse,json,time,pathlib,sys,dataclasses,importlib.metadata,math
ap=argparse.ArgumentParser(description='Validate LeRobot OpenCVCamera RGB path bound to one USB serial (Lerobot 0.6.1 tested, not any >=0.6).');ap.add_argument('--device',required=True);ap.add_argument('--serial',required=True);ap.add_argument('--out',required=True);ap.add_argument('--seconds',type=float,default=30);ap.add_argument('--width',type=int,default=640);ap.add_argument('--height',type=int,default=480);ap.add_argument('--fps',type=int,default=30);a=ap.parse_args()
if not math.isfinite(a.seconds) or a.seconds<=0:ap.error('--seconds must be finite and > 0')
if min(a.width,a.height,a.fps)<=0:ap.error('--width/--height/--fps must be > 0')
# Identity check before any camera library import: --device must be an absolute video node and its sysfs USB serial must equal --serial.
dev=pathlib.Path(a.device)
import re
if not re.fullmatch(r'/dev/video[0-9]+',a.device):raise SystemExit('--device must be exactly /dev/videoN (N digits), got: '+a.device)
node=pathlib.Path('/sys/class/video4linux')/dev.name/'device';identity=next((x for x in [node.resolve(),*node.resolve().parents] if (x/'serial').exists()),None)
if identity is None or (identity/'serial').read_text().strip()!=a.serial:raise SystemExit('wrong camera identity: sysfs serial does not match --serial')
import numpy as np
from PIL import Image
from lerobot.cameras.opencv import OpenCVCamera
from lerobot.cameras.opencv.configuration_opencv import OpenCVCameraConfig
from lerobot.cameras.configs import ColorMode,Cv2Backends
p=pathlib.Path(a.out);p.mkdir(parents=True,exist_ok=True)
cfg=OpenCVCameraConfig(index_or_path=dev,width=a.width,height=a.height,fps=a.fps,color_mode=ColorMode.RGB,fourcc='MJPG',backend=Cv2Backends.V4L2)
r={'serial_verified':a.serial,'profile_requested':{'width':a.width,'height':a.height,'fps':a.fps,'note':'requested values are not an automatic profile legality check'},'sysfs_usb':str(identity),'class':'lerobot.cameras.opencv.OpenCVCamera','version':importlib.metadata.version('lerobot'),'config':dataclasses.asdict(cfg),'partial_dependencies':True,'depth_supported':False,'cycles':[]};cam=OpenCVCamera(cfg)
try:
 for cycle in range(2):
  cam.connect();c={'connected':cam.is_connected,'sync_count':0,'async_count':0,'frames':[],'times':[]};start=time.monotonic();stop=start+(a.seconds if cycle==0 else 3)
  while time.monotonic()<stop:
   mode='sync' if c['sync_count']<10 else 'async';im=cam.read() if mode=='sync' else cam.async_read(timeout_ms=2000);c[mode+'_count']+=1;c['times'].append(time.monotonic());assert im.dtype==np.uint8 and im.shape==(a.height,a.width,3), (im.dtype,im.shape)
   if len(c['frames'])<3:c['frames'].append({'shape':im.shape,'dtype':str(im.dtype),'min':int(im.min()),'max':int(im.max()),'channel_mean':im.mean((0,1)).tolist()});Image.fromarray(im).save(p/f'cycle{cycle}_{len(c["frames"])}.png')
  if c['sync_count']+c['async_count']==0:raise RuntimeError('no frames in requested cycle')
  latest=cam.read_latest();c['latest_shape']=latest.shape;c['duration_s']=time.monotonic()-start;c['rate_hz']=(c['sync_count']+c['async_count'])/c['duration_s'];cam.disconnect();c['disconnected']=not cam.is_connected;r['cycles'].append(c)
 r['status']='passed'
except Exception as e:
 r['status']='failed';r['error']=repr(e);raise
finally:
 if cam.is_connected:cam.disconnect()
 (p/'report.json').write_text(json.dumps(r,indent=2,default=str));print(json.dumps(r,indent=2,default=str))
