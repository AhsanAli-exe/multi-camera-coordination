# Multi-Camera Threat Detection Module
import cv2
import numpy as np
from ultralytics import YOLO
import os
from config import WEAPON_CONFIDENCE,VIOLENCE_CONFIDENCE,WEAPON_MODEL,VIOLENCE_MODEL

class ThreatDetector:
    def __init__(self,weapon_model_path=None,violence_model_path=None):
        base_dir=os.path.dirname(os.path.abspath(__file__))
        weapon_path=weapon_model_path or os.path.join(base_dir,WEAPON_MODEL)
        violence_path=violence_model_path or os.path.join(base_dir,VIOLENCE_MODEL)
        
        print(f"Loading weapon model: {weapon_path}")
        self.weapon_model=YOLO(weapon_path)
        print(f"Loading violence model: {violence_path}")
        self.violence_model=YOLO(violence_path)
        
        self.weapon_threshold=WEAPON_CONFIDENCE
        self.violence_threshold=VIOLENCE_CONFIDENCE
        print(f"Detector initialized - Weapon:{self.weapon_threshold} Violence:{self.violence_threshold}")
    
    def detect(self,frame,search_region=None):
        """Run detection on frame, optionally within search region"""
        detections=[]
        
        if search_region:
            sx,sy,sw,sh=search_region
            roi=frame[sy:sy+sh,sx:sx+sw]
            offset_x,offset_y=sx,sy
        else:
            roi=frame
            offset_x,offset_y=0,0
        
        if roi.size==0:
            return detections
        
        weapon_results=self.weapon_model(roi,conf=self.weapon_threshold,verbose=False)[0]
        for box in weapon_results.boxes:
            x1,y1,x2,y2=box.xyxy[0].cpu().numpy()
            conf=float(box.conf[0])
            det=(int(x1+offset_x),int(y1+offset_y),int(x2-x1),int(y2-y1),'weapon',conf)
            detections.append(det)
        
        violence_results=self.violence_model(roi,conf=self.violence_threshold,verbose=False)[0]
        for box in violence_results.boxes:
            x1,y1,x2,y2=box.xyxy[0].cpu().numpy()
            conf=float(box.conf[0])
            det=(int(x1+offset_x),int(y1+offset_y),int(x2-x1),int(y2-y1),'violence',conf)
            detections.append(det)
        
        return detections
    
    def detect_in_region(self,frame,search_region,expected_class):
        """Detect specific threat type within search region"""
        sx,sy,sw,sh=search_region
        sx=max(0,sx)
        sy=max(0,sy)
        sw=min(sw,frame.shape[1]-sx)
        sh=min(sh,frame.shape[0]-sy)
        
        if sw<=0 or sh<=0:
            return []
        
        roi=frame[sy:sy+sh,sx:sx+sw]
        if roi.size==0:
            return []
        
        detections=[]
        if expected_class=='weapon':
            results=self.weapon_model(roi,conf=self.weapon_threshold,verbose=False)[0]
        else:
            results=self.violence_model(roi,conf=self.violence_threshold,verbose=False)[0]
        
        for box in results.boxes:
            x1,y1,x2,y2=box.xyxy[0].cpu().numpy()
            conf=float(box.conf[0])
            det=(int(x1+sx),int(y1+sy),int(x2-x1),int(y2-y1),expected_class,conf)
            detections.append(det)
        
        return detections

class TemporalFilter:
    """Filter detections requiring persistence across frames"""
    def __init__(self,required_frames=3,max_age=10):
        self.required_frames=required_frames
        self.max_age=max_age
        self.buffer=[]
    
    def add(self,has_detection):
        self.buffer.append(has_detection)
        if len(self.buffer)>self.max_age:
            self.buffer.pop(0)
    
    def is_confirmed(self):
        if len(self.buffer)<self.required_frames:
            return False
        return all(self.buffer[-self.required_frames:])
    
    def reset(self):
        self.buffer=[]
