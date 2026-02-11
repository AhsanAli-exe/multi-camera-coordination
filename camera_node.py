# Multi-Camera Coordination - Camera Node Module
import cv2
import threading
import time
import numpy as np
from detection import ThreatDetector,TemporalFilter
from geometry import predict_search_region,verify_same_object,get_nearest_camera
from communication import SocketServer,SocketClient,MessageProtocol,HeartbeatManager
from motor_interface import MotorController
from utils import draw_detections,draw_search_region,draw_status,log_event,resize_frame,FPSCounter
from config import *

class CameraNode:
    def __init__(self,cam_id,rtsp_url,is_primary=False,initial_position=0.0,
                 distance_matrix=None,all_positions=None):
        self.cam_id=cam_id
        self.rtsp_url=rtsp_url
        self.is_primary=is_primary
        self.position=initial_position
        self.distance_matrix=distance_matrix
        self.all_positions=all_positions or []
        
        self.cap=None
        self.detector=None
        self.temporal_filter=TemporalFilter(required_frames=3)
        self.motor=MotorController()
        self.motor.initialize_camera(cam_id,initial_position)
        
        self.server=None
        self.client=None
        self.heartbeat=None
        
        self.running=False
        self.frame=None
        self.frame_lock=threading.Lock()
        self.fps_counter=FPSCounter()
        
        self.current_detections=[]
        self.search_region=None
        self.verification_pending=False
        self.threat_confirmed=False
        self.status="INITIALIZING"
        self.last_verification_result=None
        
        self.pending_verification=None
        self.verification_response=None
        self.verification_event=threading.Event()
    
    def initialize(self):
        """Initialize camera and detection models"""
        log_event(self.cam_id,"INIT","Starting initialization")
        
        log_event(self.cam_id,"INIT","Connecting to camera stream")
        self.cap=cv2.VideoCapture(self.rtsp_url)
        if not self.cap.isOpened():
            log_event(self.cam_id,"ERROR",f"Failed to open {self.rtsp_url}")
            return False
        
        log_event(self.cam_id,"INIT","Loading detection models")
        self.detector=ThreatDetector()
        
        if self.is_primary:
            log_event(self.cam_id,"INIT","Starting as PRIMARY (server)")
            self.server=SocketServer()
            self.server.start(callback=self._handle_message)
            self.heartbeat=HeartbeatManager(self.server.send_to_all,self.cam_id)
        else:
            log_event(self.cam_id,"INIT","Starting as SECONDARY (client)")
            self.client=SocketClient()
            if not self.client.connect(callback=self._handle_message):
                log_event(self.cam_id,"WARN","Could not connect to primary - running standalone")
            else:
                self.heartbeat=HeartbeatManager(self.client.send,self.cam_id)
        
        if self.heartbeat:
            self.heartbeat.start()
        
        self.status="SCANNING"
        log_event(self.cam_id,"INIT","Initialization complete")
        return True
    
    def _handle_message(self,*args):
        """Handle incoming socket messages"""
        if len(args)==2:
            client_id,msg=args
        else:
            msg=args[0]
            client_id=None
        
        if msg.startswith("DETECTION:"):
            data=MessageProtocol.decode_detection(msg)
            self._handle_detection_request(data,client_id)
        elif msg.startswith("VERIFICATION:"):
            data=MessageProtocol.decode_verification(msg)
            self._handle_verification_response(data)
        elif msg.startswith("POSITION:"):
            data=MessageProtocol.decode_position(msg)
            self._handle_position_update(data)
        elif msg.startswith("HEARTBEAT:"):
            parts=msg.split(":")
            if len(parts)>=2 and self.heartbeat:
                hb_cam=int(parts[1].split(",")[0])
                self.heartbeat.update_received(hb_cam)
    
    def _handle_detection_request(self,data,client_id=None):
        """Handle detection request from another camera"""
        log_event(self.cam_id,"RECV",f"Detection request: {data['cls']} from dist={data['cam_dist']:.2f}m")
        
        center_x=data['x']+data['w']/2
        center_y=data['y']+data['h']/2
        self.search_region,expected_disp=predict_search_region(
            center_x,center_y,data['cam_dist'])
        
        self.pending_verification={
            'det':data,'expected_disp':expected_disp,'client_id':client_id}
        self.status="VERIFYING"
    
    def _handle_verification_response(self,data):
        """Handle verification response from secondary camera"""
        log_event(self.cam_id,"RECV",f"Verification: {data['result']} conf={data['confidence']:.2f}")
        self.verification_response=data
        self.verification_event.set()
    
    def _handle_position_update(self,data):
        """Handle position update from another camera"""
        cam=data['cam_id']
        pos=data['position']
        if cam<len(self.all_positions):
            self.all_positions[cam]=pos
            log_event(self.cam_id,"POS",f"Camera {cam} moved to {pos:.2f}m")
    
    def detect_threats(self):
        """Run threat detection on current frame"""
        with self.frame_lock:
            if self.frame is None:
                return []
            frame=self.frame.copy()
        
        detections=self.detector.detect(frame)
        return detections
    
    def verify_threat_in_region(self):
        """Verify threat exists in search region"""
        if not self.pending_verification or self.search_region is None:
            return
        
        with self.frame_lock:
            if self.frame is None:
                return
            frame=self.frame.copy()
        
        data=self.pending_verification
        expected_cls=data['det']['cls']
        
        region_dets=self.detector.detect_in_region(frame,self.search_region,expected_cls)
        
        if region_dets:
            det1=(data['det']['x'],data['det']['y'],data['det']['w'],
                  data['det']['h'],data['det']['cls'],0.9)
            det2=region_dets[0]
            
            is_same,conf=verify_same_object(det1,det2,data['expected_disp'])
            
            if is_same:
                log_event(self.cam_id,"VERIFY",f"CONFIRMED {expected_cls} conf={conf:.2f}")
                result=True
                self.threat_confirmed=True
            else:
                log_event(self.cam_id,"VERIFY",f"MISMATCH conf={conf:.2f}")
                result=False
                conf=conf
        else:
            log_event(self.cam_id,"VERIFY","NOT FOUND in search region")
            result=False
            conf=0.0
        
        msg=MessageProtocol.encode_verification(result,conf,self.position)
        if self.is_primary and self.server:
            client_id=data.get('client_id')
            if client_id:
                self.server.send_to_client(client_id,msg)
        elif self.client:
            self.client.send(msg)
        
        self.pending_verification=None
        self.search_region=None
        self.status="SCANNING"
    
    def request_verification(self,detection):
        """Request verification from nearest camera"""
        if self.distance_matrix is None:
            return False
        
        nearest,dist=get_nearest_camera(self.cam_id,self.distance_matrix)
        log_event(self.cam_id,"COORD",f"Requesting verification from Camera {nearest} (dist={dist:.2f}m)")
        
        x,y,w,h,cls,conf=detection
        msg=MessageProtocol.encode_detection(x,y,w,h,cls,dist,self.position)
        
        self.verification_event.clear()
        self.verification_response=None
        
        if self.is_primary and self.server:
            self.server.send_to_all(msg)
        elif self.client:
            self.client.send(msg)
        
        self.status="AWAITING VERIFICATION"
        self.verification_pending=True
        
        if self.verification_event.wait(timeout=2.0):
            self.verification_pending=False
            if self.verification_response and self.verification_response['result']:
                self.threat_confirmed=True
                log_event(self.cam_id,"ALERT","THREAT CONFIRMED BY MULTIPLE CAMERAS")
                return True
        
        self.verification_pending=False
        log_event(self.cam_id,"COORD","Verification timeout or negative")
        return False
    
    def update_position(self,delta):
        """Update camera position manually"""
        new_pos=self.position+delta
        new_pos=max(0,min(new_pos,BAR_LENGTH))
        self.position=self.motor.update_position(self.cam_id,new_pos)
        
        msg=MessageProtocol.encode_position(self.cam_id,self.position)
        if self.is_primary and self.server:
            self.server.send_to_all(msg)
        elif self.client:
            self.client.send(msg)
        
        return self.position
    
    def get_display_frame(self):
        """Get frame with overlays for display"""
        with self.frame_lock:
            if self.frame is None:
                return np.zeros((FRAME_HEIGHT,FRAME_WIDTH,3),dtype=np.uint8)
            display=self.frame.copy()
        
        if self.current_detections:
            display=draw_detections(display,self.current_detections)
        
        if self.search_region:
            display=draw_search_region(display,self.search_region)
        
        display=draw_status(display,self.cam_id,self.position,
                           self.status,self.threat_confirmed)
        
        if self.threat_confirmed:
            cv2.putText(display,"!!! THREAT CONFIRMED !!!",(FRAME_WIDTH//2-150,FRAME_HEIGHT//2),
                       cv2.FONT_HERSHEY_SIMPLEX,1.0,(0,0,255),3)
        
        return display
    
    def run(self):
        """Main camera loop"""
        self.running=True
        
        while self.running:
            ret,frame=self.cap.read()
            if not ret:
                log_event(self.cam_id,"WARN","Frame capture failed - reconnecting")
                time.sleep(0.5)
                self.cap.release()
                self.cap=cv2.VideoCapture(self.rtsp_url)
                continue
            
            frame=resize_frame(frame,FRAME_WIDTH,FRAME_HEIGHT)
            with self.frame_lock:
                self.frame=frame
            
            self.fps_counter.update()
            
            if self.pending_verification:
                self.verify_threat_in_region()
                continue
            
            if not self.verification_pending:
                detections=self.detect_threats()
                self.current_detections=detections
                
                has_threat=len(detections)>0
                self.temporal_filter.add(has_threat)
                
                if self.temporal_filter.is_confirmed() and detections:
                    best_det=max(detections,key=lambda d:d[5])
                    log_event(self.cam_id,"DETECT",f"{best_det[4]} conf={best_det[5]:.2f}")
                    
                    if self.distance_matrix is not None:
                        confirmed=self.request_verification(best_det)
                        if not confirmed:
                            self.status="SINGLE DETECTION (unverified)"
                    else:
                        self.status="DETECTION (no coordination)"
                else:
                    if not self.threat_confirmed:
                        self.status="SCANNING"
            
            time.sleep(1.0/UPDATE_RATE)
    
    def stop(self):
        """Stop camera node"""
        self.running=False
        if self.cap:
            self.cap.release()
        if self.server:
            self.server.stop()
        if self.client:
            self.client.disconnect()
        log_event(self.cam_id,"STOP","Camera node stopped")

class CameraCoordinator:
    """Coordinates multiple camera nodes"""
    def __init__(self):
        self.cameras={}
        self.threads={}
        self.distance_matrix=None
        self.positions=[]
    
    def add_camera(self,cam_id,rtsp_url,is_primary=False,initial_position=0.0):
        node=CameraNode(
            cam_id=cam_id,
            rtsp_url=rtsp_url,
            is_primary=is_primary,
            initial_position=initial_position,
            distance_matrix=self.distance_matrix,
            all_positions=self.positions
        )
        self.cameras[cam_id]=node
        self.positions.append(initial_position)
    
    def set_distance_matrix(self,matrix):
        self.distance_matrix=np.array(matrix)
        for cam in self.cameras.values():
            cam.distance_matrix=self.distance_matrix
    
    def start_all(self):
        for cam_id,node in self.cameras.items():
            if not node.initialize():
                print(f"Failed to initialize camera {cam_id}")
                continue
            thread=threading.Thread(target=node.run,daemon=True)
            thread.start()
            self.threads[cam_id]=thread
            time.sleep(0.5)
    
    def stop_all(self):
        for node in self.cameras.values():
            node.stop()
    
    def get_camera(self,cam_id):
        return self.cameras.get(cam_id)
    
    def reset_threat_status(self):
        for cam in self.cameras.values():
            cam.threat_confirmed=False
            cam.status="SCANNING"
