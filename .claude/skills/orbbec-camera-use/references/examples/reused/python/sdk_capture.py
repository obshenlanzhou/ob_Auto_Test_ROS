#!/usr/bin/env python3
"""Independent real-device SDK validation. No firmware/property writes."""
import argparse,json,pathlib,time,threading,traceback,sys,math
import numpy as np
# Camera library is imported after argument parsing, so --help and missing-argument paths never load the SDK.

# Device identity comes only from --serial; no device call happens before the run.

def obj(v):
    if isinstance(v,(str,int,float,bool,type(None))):return v
    if isinstance(v,np.ndarray):return v.tolist()
    if hasattr(v,'name') and isinstance(v.name,str):return v.name
    out={}
    for k in dir(v):
        if k.startswith('_'):continue
        try:
            x=getattr(v,k)
            if callable(x):continue
            if isinstance(x,(str,int,float,bool)):out[k]=x
            elif hasattr(x,'name') and isinstance(x.name,str):out[k]=x.name
            elif isinstance(x,np.ndarray):out[k]=x.tolist()
            elif isinstance(x,(list,tuple)):out[k]=list(x)
        except Exception:pass
    return out or str(v)

def frame_error(name, frame):
    """Validate each payload; SDK timestamps do not decide payload validity."""
    if frame is None:
        return 'missing_frame'
    if name in ('ACCEL_SENSOR', 'GYRO_SENSOR'):
        value = frame.as_accel_frame() if name == 'ACCEL_SENSOR' else frame.as_gyro_frame()
        return None if all(math.isfinite(x) for x in (value.get_x(), value.get_y(), value.get_z())) else 'nonfinite_imu'
    video = frame.as_video_frame()
    data = np.asarray(frame.get_data())
    if data.nbytes == 0:
        return 'empty_payload'
    bpp = {'RGB': 3, 'Y16': 2, 'Y8': 1}.get(frame.get_format().name)
    if bpp is None:
        return 'layout_not_validated'  # Extend the reference for other formats/strides.
    if video.get_width() <= 0 or video.get_height() <= 0 or data.nbytes != video.get_width() * video.get_height() * bpp:
        return 'invalid_payload_size'
    return None


def accept_frame(state, name, frame, host_time):
    """Count received/invalid separately; only validated payload advances the window."""
    state['received'] += 1
    try:
        reason = frame_error(name, frame)
        timestamp = frame.get_timestamp_us() if reason is None else None
    except Exception:
        reason = 'payload_access_error'
    if reason is not None:
        state['invalid'] += 1
        reasons = state['invalid_reasons']
        reasons[reason] = reasons.get(reason, 0) + 1
        return False
    state['count'] += 1
    state['valid_count'] = state['count']
    state['timestamps_us'].append(timestamp)
    state['host_monotonic'].append(host_time)
    return True


def valid_span(state):
    times = state['host_monotonic']
    return times[-1] - times[0] if len(times) > 1 else 0.0


def window_complete(state, seconds):
    return state['count'] > 1 and valid_span(state) >= seconds


def pointcloud_stats(points, mm_per_coordinate):
    if not math.isfinite(mm_per_coordinate) or mm_per_coordinate <= 0:
        raise ValueError('invalid points-frame coordinate scale')
    finite = np.isfinite(points[:, :3]).all(axis=1)
    good = points[finite & (points[:, 2] > 0)]
    if not len(good):
        return None
    z_min, z_max = float(good[:, 2].min()), float(good[:, 2].max())
    return {
        'count': len(points), 'valid_count': len(good), 'finite_ratio': float(finite.mean()),
        'positive_z_ratio': len(good) / len(points), 'position_value_scale_mm': mm_per_coordinate,
        'z_mm_min': z_min * mm_per_coordinate, 'z_mm_max': z_max * mm_per_coordinate,
        'rgb_min': good[:, 3:].min(axis=0).tolist(), 'rgb_max': good[:, 3:].max(axis=0).tolist(),
        'rgb_unique_count': len(np.unique(good[:, 3:], axis=0)),
        'coordinate_frame': 'color optical', 'xyz_array_unit': 'raw points-frame coordinate',
    }


def main():
    ap=argparse.ArgumentParser(description='Orbbec SDK capture evidence by serial (writes to --out only).');ap.add_argument('--serial',required=True);ap.add_argument('--out',required=True);ap.add_argument('--seconds',type=float,default=30);ap.add_argument('--mode',choices=['simultaneous','individual','groups'],default='simultaneous');ap.add_argument('--pointcloud-only',action='store_true',help='run the point cloud path only; avoids raw Sensor-to-Pipeline transitions');a=ap.parse_args()
    if not math.isfinite(a.seconds) or a.seconds<=0:ap.error('--seconds must be finite and > 0')
    import pyorbbecsdk as ob
    from PIL import Image
    out=pathlib.Path(a.out);out.mkdir(parents=True,exist_ok=True)
    report={'serial_requested':a.serial,'sdk_version':str(ob.get_version()),'mode':a.mode,'seconds_requested':a.seconds,'startup_grace_s':15,'duration_clock':'host_monotonic','count_semantics':'validated payload; received and invalid are separate','streams':{},'errors':[]}
    report_path = out / 'report.json'
    try:
        with report_path.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, indent=2)
    except FileExistsError:
        print(f'Capture report already exists at {report_path}; choose a new --out for this run.', file=sys.stderr)
        return 2
    def save(): report_path.write_text(json.dumps(report,indent=2,default=str), encoding='utf-8')
    stage = 'enumerate'
    try:
        ctx = ob.Context()
        ctx.set_logger_level(ob.OBLogLevel.ERROR)
        devices = ctx.query_devices()
        report['device_count'] = devices.get_count()
        stage = 'open'
        dev = devices.get_device_by_serial_number(a.serial)
        stage = 'device_info'
        info = dev.get_device_info()
        report['device'] = {key: getattr(info, 'get_' + key)() for key in
                            ('name', 'serial_number', 'firmware_version', 'pid', 'vid', 'connection_type')}
    except Exception as exc:
        report['failure_stage'] = stage
        report['errors'].append(str(exc))
        save()
        print(f'{stage} failed for {a.serial}: {exc}', file=sys.stderr)
        return 2
    save()
    sl=dev.get_sensor_list();chosen=[]
    for i in range(len(sl)):
        sensor=sl[i];name=sensor.get_type().name;pl=sensor.get_stream_profile_list();profiles=[];items=[]
        for j in range(len(pl)):
            p=pl.get_stream_profile_by_index(j);d={'index':j,'type':p.get_type().name,'format':p.get_format().name}
            if p.is_video_stream_profile():
                p=p.as_video_stream_profile();d.update(width=p.get_width(),height=p.get_height(),fps=p.get_fps())
            else:
                p=p.as_accel_stream_profile() if 'ACCEL' in name else p.as_gyro_stream_profile();d.update(sample_rate=str(p.get_sample_rate()),full_scale=str(p.get_full_scale_range()))
            profiles.append(d);items.append(p)
        if not items:
            report['errors'].append('no profiles for '+name);continue
        if items[0].is_video_stream_profile():
            # Select modest USB bandwidth with explicit valid enumerated settings.
            preferred='RGB' if 'COLOR' in name else ('Y16' if 'DEPTH' in name else 'Y8')
            ranked=sorted(range(len(items)),key=lambda j:(profiles[j]['format']!=preferred,abs(profiles[j]['width']-640)+abs(profiles[j]['height']-480),abs(profiles[j]['fps']-30)))
            k=ranked[0]
        else:k=0
        p=items[k];s={'profiles':profiles,'selected':profiles[k],'count':0,'valid_count':0,'received':0,'invalid':0,'invalid_reasons':{},'timestamps_us':[],'host_monotonic':[],'status':'not_started'}
        if p.is_video_stream_profile():s['intrinsic']=obj(p.get_intrinsic());s['distortion']=obj(p.get_distortion())
        else:s['intrinsic']=obj(p.get_intrinsic());s['unit']='m/s^2' if 'ACCEL' in name else 'rad/s'
        report['streams'][name]=s;chosen.append((name,sensor,p));save()
    # Retain all timestamps and representative unmodified SDK byte payloads.
    lock=threading.Lock()
    def callback(name):
        def receive(f):
            try:
                with lock:
                    s=report['streams'][name]
                    if not accept_frame(s,name,f,time.monotonic()):return
                    if s['count']==10:
                        s['frame_type']=str(f.get_type());s['format']=str(f.get_format());s['index']=f.get_index()
                        if 'ACCEL' in name or 'GYRO' in name:
                            f=f.as_accel_frame() if 'ACCEL' in name else f.as_gyro_frame();s['sample']=[f.get_x(),f.get_y(),f.get_z()];s['temperature']=f.get_temperature()
                        else:
                            vf=f.as_video_frame();raw=np.asarray(f.get_data()).copy();raw.tofile(out/(name.replace('/','_')+'_f10.bin'));s.update(width=vf.get_width(),height=vf.get_height(),bytes=raw.nbytes)
                            if 'DEPTH' in name and f.get_format()==ob.OBFormat.Y16:
                                if raw.nbytes!=vf.get_width()*vf.get_height()*2:raise ValueError('depth layout needs explicit stride handling')
                                df=f.as_depth_frame();vals=np.frombuffer(raw,dtype=np.uint16);s.update(dtype='uint16',depth_scale_mm=df.get_depth_scale(),valid_ratio=float(np.mean(vals>0)),min_raw=int(vals.min()),max_raw=int(vals.max()))
                            elif 'COLOR' in name and f.get_format()==ob.OBFormat.RGB:
                                im=raw.reshape(vf.get_height(),vf.get_width(),3);Image.fromarray(im).save(out/'color_f10.png');s.update(dtype='uint8',min=int(im.min()),max=int(im.max()))
                            else:s.update(dtype='uint8' if f.get_format()==ob.OBFormat.Y8 else 'uint16',nonzero_ratio=float(np.mean(raw!=0)))
            except Exception as e: report['errors'].append('callback '+name+': '+str(e))
        return receive
    groups=[chosen] if a.mode=='simultaneous' else ([[x] for x in chosen] if a.mode=='individual' else [[x for x in chosen if x[2].is_video_stream_profile()],[x for x in chosen if not x[2].is_video_stream_profile()]])
    if a.pointcloud_only:groups=[]
    for group in groups:
        started=[]
        for name,sensor,p in group:
            try:sensor.start(p,callback(name));started.append((name,sensor));report['streams'][name]['status']='streaming'
            except Exception as e:report['streams'][name]['status']='start_failed';report['streams'][name]['error']=str(e)
        start=time.monotonic()
        try:
            deadline = start + a.seconds + report['startup_grace_s']
            while started and time.monotonic() < deadline:
                with lock:
                    complete = all(window_complete(report['streams'][name], a.seconds) and 'frame_type' in report['streams'][name] for name,_ in started)
                if complete:break
                time.sleep(0.05)
        finally:
            for name,sensor in reversed(started):
                try:sensor.stop()
                except Exception as exc:report['errors'].append('stop '+name+': '+str(exc))
                state=report['streams'][name];state['duration_s']=time.monotonic()-start
                state['valid_span_s']=valid_span(state);state['rate_hz']=(state['count']-1)/state['valid_span_s'] if state['valid_span_s']>0 else 0;state['status']='received' if state['count'] else 'no_frames'
                state['timed_out']=not window_complete(state,a.seconds)
                if state['timed_out']:report['errors'].append('valid payload window timeout '+name)
                ts=state['timestamps_us'];state['timestamp_nonincreases']=sum(y<=x for x,y in zip(ts,ts[1:]))
                state['largest_host_gap_s']=max(np.diff(state['host_monotonic']),default=0)
            save()
    if not a.pointcloud_only:
        report['pointcloud']='not requested; use --pointcloud-only as a separate run'
        report['passed']=bool(report['streams']) and not report['errors'] and all(window_complete(x,a.seconds) and 'frame_type' in x and x.get('status')=='received' for x in report['streams'].values())
        save();print(json.dumps({'passed':report['passed'],'errors':report['errors']}));return 0 if report['passed'] else 2
    # RGB-D point cloud: software depth-to-color alignment in color optical frame.
    pipeline=ob.Pipeline(dev);config=ob.Config()
    color=next(p for n,s,p in chosen if 'COLOR' in n);depth=next(p for n,s,p in chosen if 'DEPTH' in n)
    if color.get_format()!=ob.OBFormat.RGB:
        report['errors'].append('pointcloud example requires an available RGB color profile');save();return 2
    report['depth_to_color_extrinsic']=obj(depth.get_extrinsic_to(color));config.enable_stream(color);config.enable_stream(depth)
    try:
        pipeline.enable_frame_sync();pipeline.start(config);align=ob.AlignFilter(align_to_stream=ob.OBStreamType.COLOR_STREAM);pc=ob.PointCloudFilter();pc.set_create_point_format(ob.OBFormat.RGB_POINT)
        for i in range(90):
            fs=pipeline.wait_for_frames(1000)
            if fs is None or fs.get_color_frame() is None or fs.get_depth_frame() is None:continue
            af=align.process(fs);pf=pc.process(af)
            if pf is None:continue
            if pf.get_format() != ob.OBFormat.RGB_POINT:
                raise ValueError('expected an RGB_POINT frame')
            points = np.frombuffer(pf.get_data(), dtype=np.float32).reshape(-1, 6).copy()
            stats = pointcloud_stats(points, pf.as_points_frame().get_position_value_scale())
            if stats is None:
                continue
            np.save(out/'xyzrgb_f90.npy', points)
            ob.save_point_cloud_to_ply(str(out/'rgb_cloud_f90.ply'), pf, save_binary=True)
            stats.update(color_source='actual RGB frame via SDK AlignFilter depth to COLOR_STREAM and RGB_POINT',
                         color_timestamp_us=fs.get_color_frame().get_timestamp_us(),
                         depth_timestamp_us=fs.get_depth_frame().get_timestamp_us())
            report['pointcloud'] = stats
            c=fs.get_color_frame();Image.fromarray(np.asarray(c.get_data()).reshape(c.get_height(),c.get_width(),3)).save(out/'cloud_source_color.png');break
    except Exception:report['errors'].append(traceback.format_exc())
    finally:
        try:pipeline.stop()
        except Exception as exc:report['errors'].append('pipeline stop: '+str(exc))
        save()
    print(json.dumps({k:v for k,v in report.items() if k!='streams'},indent=2));print({k:(v['count'],v['status']) for k,v in report['streams'].items()})
    return 0 if not report['errors'] and report.get('pointcloud',{}).get('valid_count',0)>0 else 2
if __name__=='__main__':sys.exit(main())
