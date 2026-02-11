# Multi-Camera Coordination System - Main GUI
import tkinter as tk
from tkinter import ttk,messagebox
import cv2
import numpy as np
import threading
import time
from PIL import Image,ImageTk
from camera_node import CameraCoordinator
from utils import validate_ip,generate_rtsp_url,create_display_grid
from config import *

class CameraConfigFrame(ttk.Frame):
    """Configuration frame for a single camera"""
    def __init__(self,parent,cam_num):
        super().__init__(parent)
        self.cam_num=cam_num
        
        ttk.Label(self,text=f"Camera {cam_num}",font=('Arial',10,'bold')).grid(row=0,column=0,columnspan=2,pady=5)
        
        ttk.Label(self,text="IP Address:").grid(row=1,column=0,sticky='e',padx=5)
        self.ip_var=tk.StringVar()
        self.ip_entry=ttk.Entry(self,textvariable=self.ip_var,width=20)
        self.ip_entry.grid(row=1,column=1,padx=5,pady=2)
        
        ttk.Label(self,text="Position (m):").grid(row=2,column=0,sticky='e',padx=5)
        self.pos_var=tk.StringVar(value="0.0")
        self.pos_entry=ttk.Entry(self,textvariable=self.pos_var,width=20)
        self.pos_entry.grid(row=2,column=1,padx=5,pady=2)
        
        self.primary_var=tk.BooleanVar(value=(cam_num==1))
        self.primary_check=ttk.Checkbutton(self,text="Primary",variable=self.primary_var)
        self.primary_check.grid(row=3,column=0,columnspan=2,pady=2)
    
    def get_config(self):
        ip=self.ip_var.get().strip()
        if not validate_ip(ip):
            return None
        try:
            pos=float(self.pos_var.get())
        except:
            pos=0.0
        return {
            'id':self.cam_num,
            'ip':ip,
            'position':pos,
            'is_primary':self.primary_var.get(),
            'rtsp_url':generate_rtsp_url(ip)
        }

class DistanceMatrixFrame(ttk.Frame):
    """Frame for inputting camera distance matrix"""
    def __init__(self,parent,num_cameras):
        super().__init__(parent)
        self.num_cameras=num_cameras
        self.entries={}
        
        ttk.Label(self,text="Distance Matrix (meters)",font=('Arial',10,'bold')).grid(
            row=0,column=0,columnspan=num_cameras+1,pady=5)
        
        for j in range(num_cameras):
            ttk.Label(self,text=f"Cam{j+1}").grid(row=1,column=j+1)
        
        for i in range(num_cameras):
            ttk.Label(self,text=f"Cam{i+1}").grid(row=i+2,column=0)
            for j in range(num_cameras):
                if i==j:
                    lbl=ttk.Label(self,text="0.0",width=6)
                    lbl.grid(row=i+2,column=j+1,padx=2,pady=2)
                elif j>i:
                    var=tk.StringVar(value="2.5")
                    entry=ttk.Entry(self,textvariable=var,width=6)
                    entry.grid(row=i+2,column=j+1,padx=2,pady=2)
                    self.entries[(i,j)]=var
                else:
                    lbl=ttk.Label(self,text="--",width=6)
                    lbl.grid(row=i+2,column=j+1,padx=2,pady=2)
    
    def get_matrix(self):
        matrix=np.zeros((self.num_cameras,self.num_cameras))
        for (i,j),var in self.entries.items():
            try:
                val=float(var.get())
            except:
                val=0.0
            matrix[i][j]=val
            matrix[j][i]=val
        return matrix

class SetupWindow:
    """Initial setup window for system configuration"""
    def __init__(self):
        self.root=tk.Tk()
        self.root.title("Multi-Camera Coordination - Setup")
        self.root.geometry("500x600")
        self.root.resizable(False,False)
        
        self.config=None
        self.camera_frames=[]
        self.distance_frame=None
        
        self._create_widgets()
    
    def _create_widgets(self):
        main_frame=ttk.Frame(self.root,padding=10)
        main_frame.pack(fill='both',expand=True)
        
        ttk.Label(main_frame,text="Multi-Camera Coordination System",
                 font=('Arial',14,'bold')).pack(pady=10)
        ttk.Label(main_frame,text="Research Paper Proof-of-Concept",
                 font=('Arial',10)).pack()
        
        ttk.Separator(main_frame,orient='horizontal').pack(fill='x',pady=10)
        
        num_frame=ttk.Frame(main_frame)
        num_frame.pack(pady=5)
        ttk.Label(num_frame,text="Number of Cameras:").pack(side='left',padx=5)
        self.num_cameras_var=tk.StringVar(value="2")
        self.num_spin=ttk.Spinbox(num_frame,from_=2,to=8,width=5,
                                  textvariable=self.num_cameras_var,
                                  command=self._update_camera_frames)
        self.num_spin.pack(side='left',padx=5)
        
        self.cameras_container=ttk.Frame(main_frame)
        self.cameras_container.pack(pady=10,fill='x')
        
        self.distance_container=ttk.Frame(main_frame)
        self.distance_container.pack(pady=10)
        
        self._update_camera_frames()
        
        ttk.Separator(main_frame,orient='horizontal').pack(fill='x',pady=10)
        
        btn_frame=ttk.Frame(main_frame)
        btn_frame.pack(pady=10)
        
        ttk.Button(btn_frame,text="Start System",command=self._start_system).pack(side='left',padx=5)
        ttk.Button(btn_frame,text="Load Defaults",command=self._load_defaults).pack(side='left',padx=5)
        ttk.Button(btn_frame,text="Exit",command=self.root.quit).pack(side='left',padx=5)
    
    def _update_camera_frames(self):
        for frame in self.camera_frames:
            frame.destroy()
        self.camera_frames=[]
        
        try:
            num=int(self.num_cameras_var.get())
        except:
            num=2
        
        for i in range(num):
            frame=CameraConfigFrame(self.cameras_container,i+1)
            frame.pack(side='left',padx=10,pady=5)
            self.camera_frames.append(frame)
        
        if self.distance_frame:
            self.distance_frame.destroy()
        self.distance_frame=DistanceMatrixFrame(self.distance_container,num)
        self.distance_frame.pack()
    
    def _load_defaults(self):
        if len(self.camera_frames)>=2:
            self.camera_frames[0].ip_var.set("169.254.108.104")
            self.camera_frames[0].pos_var.set("0.0")
            self.camera_frames[0].primary_var.set(True)
            self.camera_frames[1].ip_var.set("169.254.33.232")
            self.camera_frames[1].pos_var.set("0.0")
            self.camera_frames[1].primary_var.set(False)
    
    def _start_system(self):
        cameras=[]
        has_primary=False
        
        for frame in self.camera_frames:
            cfg=frame.get_config()
            if cfg is None:
                messagebox.showerror("Error",f"Invalid IP address for Camera {frame.cam_num}")
                return
            cameras.append(cfg)
            if cfg['is_primary']:
                has_primary=True
        
        if not has_primary:
            cameras[0]['is_primary']=True
        
        distance_matrix=self.distance_frame.get_matrix()
        
        self.config={
            'cameras':cameras,
            'distance_matrix':distance_matrix.tolist()
        }
        
        self.root.destroy()
    
    def run(self):
        self.root.mainloop()
        return self.config

class MainWindow:
    """Main surveillance window with live feeds"""
    def __init__(self,config):
        self.config=config
        self.coordinator=CameraCoordinator()
        
        self.root=tk.Tk()
        self.root.title("Multi-Camera Coordination System")
        self.root.geometry("1300x700")
        
        self.selected_camera=tk.IntVar(value=1)
        self.running=True
        self.alarm_active=False
        
        self._setup_coordinator()
        self._create_widgets()
        self._bind_keys()
    
    def _setup_coordinator(self):
        for cam_cfg in self.config['cameras']:
            self.coordinator.add_camera(
                cam_id=cam_cfg['id'],
                rtsp_url=cam_cfg['rtsp_url'],
                is_primary=cam_cfg['is_primary'],
                initial_position=cam_cfg['position']
            )
        self.coordinator.set_distance_matrix(self.config['distance_matrix'])
    
    def _create_widgets(self):
        main_frame=ttk.Frame(self.root)
        main_frame.pack(fill='both',expand=True,padx=5,pady=5)
        
        video_frame=ttk.Frame(main_frame)
        video_frame.pack(side='left',fill='both',expand=True)
        
        self.canvas=tk.Canvas(video_frame,bg='black')
        self.canvas.pack(fill='both',expand=True)
        
        control_frame=ttk.Frame(main_frame,width=250)
        control_frame.pack(side='right',fill='y',padx=5)
        control_frame.pack_propagate(False)
        
        ttk.Label(control_frame,text="Controls",font=('Arial',12,'bold')).pack(pady=10)
        
        ttk.Separator(control_frame,orient='horizontal').pack(fill='x',pady=5)
        
        ttk.Label(control_frame,text="Camera Position Control",font=('Arial',10,'bold')).pack(pady=5)
        
        cam_select=ttk.Frame(control_frame)
        cam_select.pack(pady=5)
        ttk.Label(cam_select,text="Select Camera:").pack(side='left')
        for cam_cfg in self.config['cameras']:
            ttk.Radiobutton(cam_select,text=str(cam_cfg['id']),
                           variable=self.selected_camera,value=cam_cfg['id']).pack(side='left')
        
        pos_btns=ttk.Frame(control_frame)
        pos_btns.pack(pady=5)
        ttk.Button(pos_btns,text="← -0.5m",command=lambda:self._move_camera(-0.5)).pack(side='left',padx=2)
        ttk.Button(pos_btns,text="+0.5m →",command=lambda:self._move_camera(0.5)).pack(side='left',padx=2)
        
        self.pos_label=ttk.Label(control_frame,text="Position: 0.0m")
        self.pos_label.pack(pady=5)
        
        ttk.Separator(control_frame,orient='horizontal').pack(fill='x',pady=10)
        
        ttk.Label(control_frame,text="System Status",font=('Arial',10,'bold')).pack(pady=5)
        
        self.status_text=tk.Text(control_frame,height=10,width=28,state='disabled')
        self.status_text.pack(pady=5)
        
        ttk.Separator(control_frame,orient='horizontal').pack(fill='x',pady=10)
        
        self.alarm_btn=ttk.Button(control_frame,text="RESET ALARM",
                                  command=self._reset_alarm,state='disabled')
        self.alarm_btn.pack(pady=5)
        
        ttk.Button(control_frame,text="Stop System",command=self._stop).pack(pady=5)
        
        ttk.Separator(control_frame,orient='horizontal').pack(fill='x',pady=10)
        
        ttk.Label(control_frame,text="Keyboard Controls:",font=('Arial',9)).pack()
        ttk.Label(control_frame,text="1-9: Select camera",font=('Arial',8)).pack()
        ttk.Label(control_frame,text="←/→: Move ±0.5m",font=('Arial',8)).pack()
        ttk.Label(control_frame,text="R: Reset alarm",font=('Arial',8)).pack()
        ttk.Label(control_frame,text="Q: Quit",font=('Arial',8)).pack()
    
    def _bind_keys(self):
        self.root.bind('<Left>',lambda e:self._move_camera(-0.5))
        self.root.bind('<Right>',lambda e:self._move_camera(0.5))
        self.root.bind('<r>',lambda e:self._reset_alarm())
        self.root.bind('<R>',lambda e:self._reset_alarm())
        self.root.bind('<q>',lambda e:self._stop())
        self.root.bind('<Q>',lambda e:self._stop())
        for i in range(1,10):
            self.root.bind(str(i),lambda e,n=i:self.selected_camera.set(n))
    
    def _move_camera(self,delta):
        cam_id=self.selected_camera.get()
        cam=self.coordinator.get_camera(cam_id)
        if cam:
            new_pos=cam.update_position(delta)
            self.pos_label.config(text=f"Position: {new_pos:.1f}m")
    
    def _reset_alarm(self):
        self.alarm_active=False
        self.coordinator.reset_threat_status()
        self.alarm_btn.config(state='disabled')
    
    def _update_status(self):
        self.status_text.config(state='normal')
        self.status_text.delete('1.0','end')
        
        for cam_id,cam in self.coordinator.cameras.items():
            status=f"Cam {cam_id}: {cam.status}\n"
            status+=f"  Pos: {cam.position:.1f}m\n"
            status+=f"  FPS: {cam.fps_counter.get_fps():.1f}\n"
            if cam.threat_confirmed:
                status+="  *** THREAT ***\n"
            self.status_text.insert('end',status+"\n")
        
        self.status_text.config(state='disabled')
    
    def _check_alarms(self):
        for cam in self.coordinator.cameras.values():
            if cam.threat_confirmed and not self.alarm_active:
                self.alarm_active=True
                self.alarm_btn.config(state='normal')
                self._trigger_alarm()
                break
    
    def _trigger_alarm(self):
        print("\n" + "!"*60)
        print("!!! THREAT CONFIRMED BY MULTIPLE CAMERAS !!!")
        print("!"*60 + "\n")
        try:
            import winsound
            threading.Thread(target=lambda:winsound.Beep(1000,500),daemon=True).start()
        except:
            pass
    
    def _update_display(self):
        if not self.running:
            return
        
        frames=[]
        for cam_id in sorted(self.coordinator.cameras.keys()):
            cam=self.coordinator.cameras[cam_id]
            frame=cam.get_display_frame()
            frames.append(frame)
        
        if frames:
            if len(frames)==1:
                display=frames[0]
            elif len(frames)==2:
                display=np.hstack(frames)
            else:
                cols=2
                rows=(len(frames)+cols-1)//cols
                while len(frames)<rows*cols:
                    frames.append(np.zeros_like(frames[0]))
                grid_rows=[]
                for r in range(rows):
                    grid_rows.append(np.hstack(frames[r*cols:(r+1)*cols]))
                display=np.vstack(grid_rows)
            
            display=cv2.cvtColor(display,cv2.COLOR_BGR2RGB)
            
            canvas_w=self.canvas.winfo_width()
            canvas_h=self.canvas.winfo_height()
            if canvas_w>1 and canvas_h>1:
                h,w=display.shape[:2]
                scale=min(canvas_w/w,canvas_h/h)
                new_w,new_h=int(w*scale),int(h*scale)
                display=cv2.resize(display,(new_w,new_h))
            
            img=Image.fromarray(display)
            self.photo=ImageTk.PhotoImage(image=img)
            self.canvas.delete('all')
            self.canvas.create_image(canvas_w//2,canvas_h//2,image=self.photo,anchor='center')
        
        self._update_status()
        self._check_alarms()
        
        if self.running:
            self.root.after(100,self._update_display)
    
    def _stop(self):
        self.running=False
        self.coordinator.stop_all()
        self.root.destroy()
    
    def run(self):
        self.coordinator.start_all()
        time.sleep(1)
        self.root.after(100,self._update_display)
        self.root.mainloop()

def main():
    print("="*60)
    print("MULTI-CAMERA COORDINATION SYSTEM")
    print("Research Paper Proof-of-Concept")
    print("="*60)
    
    setup=SetupWindow()
    config=setup.run()
    
    if config is None:
        print("Setup cancelled")
        return
    
    print("\nConfiguration:")
    for cam in config['cameras']:
        print(f"  Camera {cam['id']}: {cam['ip']} @ {cam['position']}m {'(PRIMARY)' if cam['is_primary'] else ''}")
    print(f"  Distance Matrix: {config['distance_matrix']}")
    print("\nStarting system...")
    
    main_window=MainWindow(config)
    main_window.run()
    
    print("\nSystem shutdown complete")

if __name__=="__main__":
    main()
