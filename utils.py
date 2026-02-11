# Multi-Camera Utility Functions
import cv2
import re
import time
import numpy as np
from datetime import datetime

def draw_detections(frame,detections,color=(0,0,255),thickness=2):
    """Draw bounding boxes for detections"""
    for det in detections:
        x,y,w,h,cls,conf=det
        cv2.rectangle(frame,(x,y),(x+w,y+h),color,thickness)
        label=f"{cls}:{conf:.2f}"
        cv2.putText(frame,label,(x,y-5),cv2.FONT_HERSHEY_SIMPLEX,0.5,color,1)
    return frame

def draw_search_region(frame,region,color=(0,255,255),thickness=2):
    """Draw search region rectangle"""
    if region:
        x,y,w,h=region
        cv2.rectangle(frame,(x,y),(x+w,y+h),color,thickness)
        cv2.putText(frame,"SEARCH",(x,y-5),cv2.FONT_HERSHEY_SIMPLEX,0.5,color,1)
    return frame

def draw_status(frame,cam_id,position,status,is_threat=False):
    """Draw camera status overlay"""
    h,w=frame.shape[:2]
    
    if is_threat:
        overlay=frame.copy()
        cv2.rectangle(overlay,(0,0),(w,60),(0,0,180),-1)
        frame=cv2.addWeighted(overlay,0.7,frame,0.3,0)
        status_color=(255,255,255)
    else:
        cv2.rectangle(frame,(0,0),(w,60),(40,40,40),-1)
        status_color=(0,255,0) if status=="SAFE" else (0,255,255)
    
    cv2.putText(frame,f"CAM {cam_id} | POS: {position:.1f}m",(10,25),
                cv2.FONT_HERSHEY_SIMPLEX,0.6,(255,255,255),1)
    cv2.putText(frame,status,(10,50),cv2.FONT_HERSHEY_SIMPLEX,0.6,status_color,2)
    return frame

def log_event(cam_id,event_type,details=""):
    """Log events with timestamp"""
    ts=datetime.now().strftime("%H:%M:%S.%f")[:-3]
    print(f"[{ts}][CAM{cam_id}] {event_type}: {details}")

def validate_ip(ip):
    """Validate IP address format"""
    pattern=r'^(\d{1,3}\.){3}\d{1,3}$'
    if not re.match(pattern,ip):
        return False
    parts=ip.split('.')
    return all(0<=int(p)<=255 for p in parts)

def generate_rtsp_url(ip,template="rtsp://admin:ahsanali72@{ip}/Streaming/Channels/101/"):
    """Generate RTSP URL from IP"""
    return template.format(ip=ip)

def resize_frame(frame,width=640,height=480):
    """Resize frame to standard dimensions"""
    return cv2.resize(frame,(width,height))

def create_display_grid(frames,cols=2):
    """Create grid display from multiple frames"""
    if not frames:
        return None
    
    n=len(frames)
    rows=(n+cols-1)//cols
    h,w=frames[0].shape[:2]
    
    grid=[]
    for r in range(rows):
        row_frames=[]
        for c in range(cols):
            idx=r*cols+c
            if idx<n:
                row_frames.append(frames[idx])
            else:
                row_frames.append(np.zeros((h,w,3),dtype=np.uint8))
        grid.append(np.hstack(row_frames))
    
    return np.vstack(grid)


class FPSCounter:
    def __init__(self,avg_frames=30):
        self.times=[]
        self.avg_frames=avg_frames
    
    def update(self):
        self.times.append(time.time())
        if len(self.times)>self.avg_frames:
            self.times.pop(0)
    
    def get_fps(self):
        if len(self.times)<2:
            return 0.0
        return (len(self.times)-1)/(self.times[-1]-self.times[0])
