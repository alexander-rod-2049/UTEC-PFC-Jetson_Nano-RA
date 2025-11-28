import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import Image, CameraInfo
from std_srvs.srv import SetBool, Trigger
from geometry_msgs.msg import PointStamped
import cv2
from cv_bridge import CvBridge
import numpy as np
import subprocess
import os
import time
import shutil
import math
from datetime import datetime

class BeachCleanerVision(Node):
    def __init__(self):
        super().__init__('vision_controller')
        
        # --- 1. RUTAS ---
        self.ram_dir = "/dev/shm"
        self.img_name = "scan.jpg"
        self.ram_img_path = os.path.join(self.ram_dir, self.img_name)
        
        self.base_pfc = "/home/jetson/PFCII"
        
        # --- CORRECCIÓN AQUÍ ---
        self.yolo_project_folder = "yolo_runs"  # <--- Faltaba esta variable
        self.yolo_project_dir = os.path.join(self.base_pfc, self.yolo_project_folder)
        # -----------------------
        
        self.history_dir = os.path.join(self.base_pfc, "registros_tesis")
        
        if not os.path.exists(self.history_dir): os.makedirs(self.history_dir)
        self.csv_file = os.path.join(self.history_dir, "datalog.csv")
        if not os.path.exists(self.csv_file):
            with open(self.csv_file, "w") as f:
                f.write("Fecha,Clase,X_m,Y_m,Z_m,Distancia_Wincha_m,Carpeta_Ref\n")

        # --- 2. VARIABLES ---
        self.bridge = CvBridge()
        self.is_capturing = False 
        self.frame_color = None 
        self.frame_depth = None 
        
        self.fx = 0.0; self.fy = 0.0; self.cx = 0.0; self.cy = 0.0
        self.camera_info_received = False

        # --- 3. SERVICIOS ---
        self.cli_color = self.create_client(SetBool, '/toggle_color')
        self.cli_depth = self.create_client(SetBool, '/toggle_depth')
        while not self.cli_color.wait_for_service(timeout_sec=1.0):
            self.get_logger().warn('⏳ Esperando driver...')
        self.set_camera_stream(False)

        # QoS
        qos = QoSProfile(reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST, depth=1)

        # --- 4. SUSCRIPTORES ---
        self.create_subscription(CameraInfo, '/depth/camera_info', self.callback_info, 10)
        self.create_subscription(Image, '/color/image_raw', self.callback_color, qos)
        self.create_subscription(Image, '/depth/image_raw', self.callback_depth, qos)
        
        self.target_pub = self.create_publisher(PointStamped, '/vision/target_coords', 10)
        self.get_logger().info('🚀 SISTEMA LISTO (Corrección Applied).')

    def callback_info(self, msg):
        if not self.camera_info_received:
            self.fx = msg.k[0]; self.cx = msg.k[2]
            self.fy = msg.k[4]; self.cy = msg.k[5]
            self.camera_info_received = True
            self.get_logger().info(f'📸 CALIBRACIÓN: fx={self.fx:.1f}')

    def set_camera_stream(self, enable: bool):
        req = SetBool.Request(); req.data = enable
        self.cli_color.call_async(req); self.cli_depth.call_async(req)

    def trigger_pipeline(self):
        if self.is_capturing: return
        self.get_logger().info('⚡ FOTO SOLICITADA')
        self.is_capturing = True
        self.frame_color = None
        self.frame_depth = None
        self.set_camera_stream(True)

    def check_complete(self):
        if self.frame_color is not None and self.frame_depth is not None:
            self.get_logger().info('📦 PAREJA COMPLETADA. Procesando...')
            self.set_camera_stream(False) 
            self.is_capturing = False     
            self.execute_pipeline()

    def callback_color(self, msg):
        if self.is_capturing and self.frame_color is None:
            self.frame_color = msg
            self.check_complete()

    def callback_depth(self, msg):
        if self.is_capturing and self.frame_depth is None:
            self.frame_depth = msg
            self.check_complete()

    def execute_pipeline(self):
        if not self.camera_info_received:
            self.fx, self.fy, self.cx, self.cy = 500.0, 500.0, 512.0, 512.0

        try:
            cv_img = self.bridge.imgmsg_to_cv2(self.frame_color, desired_encoding='bgr8')
            cv_depth = self.bridge.imgmsg_to_cv2(self.frame_depth, desired_encoding='passthrough')
            cv2.imwrite(self.ram_img_path, cv_img)
            
            ts_str = datetime.now().strftime("%H%M%S")
            folder = f"run_{ts_str}" 
            
            cmd = (
                f"docker exec yolo_robot /ultralytics/PFCII/fix_run.sh "
                f"yolo predict model=/ultralytics/PFCII/modelos_s/best_s1.engine "
                f"source=/dev/shm/{self.img_name} "
                f"project=/ultralytics/PFCII/{self.yolo_project_folder} " 
                f"name={folder} save_txt=True exist_ok=True"
            )
            
            t0 = time.time()
            subprocess.run(cmd, shell=True, check=True)
            self.get_logger().info(f'✅ Inferencia: {time.time()-t0:.2f}s')

            txt_path = os.path.join(self.yolo_project_dir, folder, "labels", "scan.txt")
            if os.path.exists(txt_path):
                self.process_detections(txt_path, cv_depth, self.frame_color.header, folder)
            else:
                self.get_logger().warn(f"🧹 Nada en {folder}")

        except Exception as e:
            self.get_logger().error(f"❌ Error: {e}")

    def process_detections(self, txt_path, depth_img, header, folder):
        with open(txt_path, 'r') as f: lines = f.readlines()
        h_depth, w_depth = depth_img.shape # 1024x1024
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        for line in lines:
            parts = line.strip().split()
            cls_id = int(parts[0])
            x_n, y_n = float(parts[1]), float(parts[2])
            
            # Mapeo 16:9 (Color) -> 1:1 (Depth)
            # Asumiendo que el objeto está en el FOV común
            u = int(x_n * w_depth)
            v = int(y_n * h_depth)
            u = max(0, min(u, w_depth - 1)); v = max(0, min(v, h_depth - 1))
            
            z_raw = depth_img[v, u]
            if z_raw == 0:
                roi = depth_img[max(0,v-2):min(h_depth,v+3), max(0,u-2):min(w_depth,u+3)]
                valid = roi[roi > 0]
                if len(valid) > 0: z_raw = np.mean(valid)
                else: continue 

            z_m = z_raw / 1000.0 
            x_m = (u - self.cx) * z_m / self.fx
            y_m = (v - self.cy) * z_m / self.fy
            dist = math.sqrt(x_m**2 + y_m**2 + z_m**2)

            pt = PointStamped()
            pt.header = header
            pt.point.x = x_m; pt.point.y = y_m; pt.point.z = z_m
            self.target_pub.publish(pt)
            
            self.get_logger().info(f"🎯 CLS {cls_id} | WINCHA: {dist:.3f}m | Z: {z_m:.2f}m")
            with open(self.csv_file, "a") as f:
                f.write(f"{ts},{cls_id},{x_m:.3f},{y_m:.3f},{z_m:.3f},{dist:.3f},{folder}\n")

def main(args=None):
    rclpy.init(args=args)
    node = BeachCleanerVision()
    node.create_timer(10.0, node.trigger_pipeline) 
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()