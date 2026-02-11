# Multi-Camera Socket Communication Module
import socket
import threading
import json
import time
from config import SOCKET_PORT,SOCKET_HOST,UPDATE_RATE

class MessageProtocol:
    @staticmethod
    def encode_detection(x,y,w,h,cls,cam_dist,position):
        return f"DETECTION:{x},{y},{w},{h},{cls},{cam_dist},{position}"
    
    @staticmethod
    def decode_detection(msg):
        parts=msg.replace("DETECTION:","").split(",")
        return {
            'x':float(parts[0]),'y':float(parts[1]),
            'w':float(parts[2]),'h':float(parts[3]),
            'cls':parts[4],'cam_dist':float(parts[5]),
            'position':float(parts[6])
        }
    
    @staticmethod
    def encode_verification(result,confidence,position):
        return f"VERIFICATION:{result},{confidence},{position}"
    
    @staticmethod
    def decode_verification(msg):
        parts=msg.replace("VERIFICATION:","").split(",")
        return {
            'result':parts[0]=='TRUE',
            'confidence':float(parts[1]),
            'position':float(parts[2])
        }
    
    @staticmethod
    def encode_position(cam_id,position):
        return f"POSITION:{cam_id},{position}"
    
    @staticmethod
    def decode_position(msg):
        parts=msg.replace("POSITION:","").split(",")
        return {'cam_id':int(parts[0]),'position':float(parts[1])}
    
    @staticmethod
    def encode_heartbeat(cam_id,status):
        return f"HEARTBEAT:{cam_id},{status}"

class SocketServer:
    def __init__(self,host=SOCKET_HOST,port=SOCKET_PORT):
        self.host=host
        self.port=port
        self.server=None
        self.clients={}
        self.running=False
        self.lock=threading.Lock()
        self.message_callback=None
    
    def start(self,callback=None):
        self.message_callback=callback
        self.server=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        self.server.bind((self.host,self.port))
        self.server.listen(5)
        self.running=True
        threading.Thread(target=self._accept_connections,daemon=True).start()
        print(f"[SERVER] Listening on {self.host}:{self.port}")
    
    def _accept_connections(self):
        while self.running:
            try:
                self.server.settimeout(1.0)
                client,addr=self.server.accept()
                client_id=len(self.clients)+1
                with self.lock:
                    self.clients[client_id]=client
                print(f"[SERVER] Client {client_id} connected from {addr}")
                threading.Thread(target=self._handle_client,args=(client_id,client),daemon=True).start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[SERVER] Accept error: {e}")
    
    def _handle_client(self,client_id,client):
        buffer=""
        while self.running:
            try:
                client.settimeout(2.0)
                data=client.recv(4096).decode('utf-8')
                if not data:
                    break
                buffer+=data
                while '\n' in buffer:
                    msg,buffer=buffer.split('\n',1)
                    if self.message_callback:
                        self.message_callback(client_id,msg.strip())
            except socket.timeout:
                continue
            except Exception as e:
                print(f"[SERVER] Client {client_id} error: {e}")
                break
        with self.lock:
            if client_id in self.clients:
                del self.clients[client_id]
        print(f"[SERVER] Client {client_id} disconnected")
    
    def send_to_all(self,message):
        with self.lock:
            for cid,client in list(self.clients.items()):
                try:
                    client.sendall((message+'\n').encode('utf-8'))
                except:
                    del self.clients[cid]
    
    def send_to_client(self,client_id,message):
        with self.lock:
            if client_id in self.clients:
                try:
                    self.clients[client_id].sendall((message+'\n').encode('utf-8'))
                    return True
                except:
                    del self.clients[client_id]
        return False
    
    def stop(self):
        self.running=False
        with self.lock:
            for client in self.clients.values():
                try:
                    client.close()
                except:
                    pass
            self.clients.clear()
        if self.server:
            self.server.close()
        print("[SERVER] Stopped")

class SocketClient:
    def __init__(self,host=SOCKET_HOST,port=SOCKET_PORT):
        self.host=host
        self.port=port
        self.socket=None
        self.running=False
        self.message_callback=None
        self.connected=False
    
    def connect(self,callback=None,retries=5):
        self.message_callback=callback
        for i in range(retries):
            try:
                self.socket=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
                self.socket.connect((self.host,self.port))
                self.connected=True
                self.running=True
                threading.Thread(target=self._receive_loop,daemon=True).start()
                print(f"[CLIENT] Connected to {self.host}:{self.port}")
                return True
            except Exception as e:
                print(f"[CLIENT] Connection attempt {i+1} failed: {e}")
                time.sleep(1)
        return False
    
    def _receive_loop(self):
        buffer=""
        while self.running:
            try:
                self.socket.settimeout(2.0)
                data=self.socket.recv(4096).decode('utf-8')
                if not data:
                    break
                buffer+=data
                while '\n' in buffer:
                    msg,buffer=buffer.split('\n',1)
                    if self.message_callback:
                        self.message_callback(msg.strip())
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[CLIENT] Receive error: {e}")
                break
        self.connected=False
        print("[CLIENT] Disconnected")
    
    def send(self,message):
        if not self.connected:
            return False
        try:
            self.socket.sendall((message+'\n').encode('utf-8'))
            return True
        except Exception as e:
            print(f"[CLIENT] Send error: {e}")
            self.connected=False
            return False
    
    def disconnect(self):
        self.running=False
        self.connected=False
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
        print("[CLIENT] Disconnected")

class HeartbeatManager:
    def __init__(self,send_func,cam_id,interval=5.0):
        self.send_func=send_func
        self.cam_id=cam_id
        self.interval=interval
        self.running=False
        self.last_received={}
    
    def start(self):
        self.running=True
        threading.Thread(target=self._heartbeat_loop,daemon=True).start()
    
    def _heartbeat_loop(self):
        while self.running:
            msg=MessageProtocol.encode_heartbeat(self.cam_id,'ACTIVE')
            self.send_func(msg)
            time.sleep(self.interval)
    
    def update_received(self,cam_id):
        self.last_received[cam_id]=time.time()
    
    def is_alive(self,cam_id,timeout=10.0):
        if cam_id not in self.last_received:
            return False
        return (time.time()-self.last_received[cam_id])<timeout
    
    def stop(self):
        self.running=False
