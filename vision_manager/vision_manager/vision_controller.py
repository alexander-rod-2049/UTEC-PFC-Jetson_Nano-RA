import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image, CameraInfo
from std_srvs.srv import SetBool
from geometry_msgs.msg import PointStamped
import message_filters
import cv2
from cv_bridge import CvBridge
import numpy as np
import subprocess
import os
import time
import shutil

class BeachCleanerVision(Node):
    def __init__(self):
        super().__init__('vision_controller')
        
        # --- 1. CONFIGURACIÓN DE RUTAS ---
        # RAM para intercambio rápido (Input)
        self.ram_dir = "/dev/shm"
        self.img_name = "scan.jpg"
        self.ram_img_path = os.path.join(self.ram_dir, self.img_name)
        
        # DISCO para resultados persistentes (Output de YOLO)
        # Mapeo: Host /home/jetson/PFCII <-> Docker /ultralytics/PFCII
        self.host_base_dir = "/home/jetson/PFCII/intercambio/prueba_manual"
        
        # --- 2. VARIABLES DE ESTADO ---
        self.bridge = CvBridge()
        self.is_capturing = False 
        self.fx = 0.0
        self.fy = 0.0
        self.cx = 0.0
        self.cy = 0.0
        self.camera_info_received = False

        # --- 3. CLIENTES DE SERVICIO (TOGGLE) ---
        self.cli_color = self.create_client(SetBool, '/toggle_color')
        self.cli_depth = self.create_client(SetBool, '/toggle_depth')
        
        self.get_logger().info('🔌 Conectando servicios...')
        while not self.cli_color.wait_for_service(timeout_sec=1.0) or \
              not self.cli_depth.wait_for_service(timeout_sec=1.0):
            self.get_logger().warn('⏳ Esperando servicios /toggle_...')
            
        self.get_logger().info('✅ Servicios conectados. Apagando sensores...')
        self.set_camera_stream(False)

        # --- 4. SUSCRIPTORES ---
        # Intrínsecos (Solo una vez)
        self.info_sub = self.create_subscription(CameraInfo, '/depth/camera_info', self.callback_camera_info, 10)

        # Sincronización RGB-D
        self.color_sub = message_filters.Subscriber(self, Image, '/color/image_raw')
        self.depth_sub = message_filters.Subscriber(self, Image, '/depth/image_raw')

        self.ts = message_filters.ApproximateTimeSynchronizer(
            [self.color_sub, self.depth_sub], queue_size=10, slop=0.3
        )
        self.ts.registerCallback(self.callback_sync)

        # Publicador de Coordenadas
        self.target_pub = self.create_publisher(PointStamped, '/vision/target_coords', 10)

        self.get_logger().info('🚀 SISTEMA LISTO. Esperando 10s para iniciar...')

    def callback_camera_info(self, msg):
        if not self.camera_info_received:
            self.fx = msg.k[0]
            self.cx = msg.k[2]
            self.fy = msg.k[4]
            self.cy = msg.k[5]
            self.camera_info_received = True
            self.get_logger().info(f'📸 CALIBRADO: fx={self.fx:.1f}, cx={self.cx:.1f}, fy={self.fy:.1f}, cy={self.cy:.1f}')
            self.destroy_subscription(self.info_sub)

    def set_camera_stream(self, enable: bool):
        req = SetBool.Request()
        req.data = enable
        self.cli_color.call_async(req)
        self.cli_depth.call_async(req)
        if enable: self.get_logger().info('---> 👁️ ENCENDIENDO')
        else:      self.get_logger().info('---> 💤 APAGANDO')

    def trigger_pipeline(self):
        if self.is_capturing:
            self.get_logger().warn('⚠️ Procesamiento anterior en curso...')
            return
        self.get_logger().info('⚡ SOLICITUD DE FOTO')
        self.is_capturing = True
        self.set_camera_stream(True)

    def callback_sync(self, color_msg, depth_msg):
        if not self.is_capturing: return

        self.get_logger().info('📦 FRAMES RECIBIDOS. Apagando y Procesando...')
        self.set_camera_stream(False)
        self.is_capturing = False

        if not self.camera_info_received:
            self.get_logger().warn('⚠️ Sin calibración aún. Usando valores nominales.')
            self.fx, self.fy, self.cx, self.cy = 970.0, 970.0, 512.0, 512.0

        try:
            # 1. Guardar en RAM (Input para YOLO)
            cv_img = self.bridge.imgmsg_to_cv2(color_msg, desired_encoding='bgr8')
            cv_depth = self.bridge.imgmsg_to_cv2(depth_msg, desired_encoding='passthrough')
            cv2.imwrite(self.ram_img_path, cv_img)
            
            # 2. Ejecutar YOLO via Docker
            # NOTA: Usamos 'scan.jpg' como source. YOLO creará 'labels/scan.txt'
            docker_cmd = (
                "docker exec yolo_robot /ultralytics/PFCII/fix_run.sh "
                "yolo predict "
                "model=/ultralytics/PFCII/modelos_s/best_s1.engine "
                f"source=/dev/shm/{self.img_name} "
                "project=/ultralytics/PFCII/intercambio "
                "name=prueba_manual "
                "save_txt=True "
                "exist_ok=True"
            )
            
            self.get_logger().info('🤖 Ejecutando Inferencia YOLO...')
            start_t = time.time()
            subprocess.run(docker_cmd, shell=True, check=True)
            dt = time.time() - start_t
            self.get_logger().info(f'✅ Inferencia lista en {dt:.2f}s')

            # 3. Leer Resultados del Disco (Host Path)
            # YOLO estructura: project/name/labels/nombre_imagen.txt
            # Nombre imagen es 'scan.jpg', el txt será 'scan.txt'
            txt_path = os.path.join(self.host_base_dir, "labels", "scan.txt")
            
            if os.path.exists(txt_path):
                self.process_detections(txt_path, cv_depth, color_msg.header)
            else:
                self.get_logger().info(f"🧹 No se detectó basura (No existe {txt_path})")

        except subprocess.CalledProcessError:
            self.get_logger().error("❌ Error llamando a Docker. ¿Está corriendo el contenedor 'yolo_robot'?")
        except Exception as e:
            self.get_logger().error(f"❌ Error general: {e}")

    def process_detections(self, txt_path, depth_img, header):
        with open(txt_path, 'r') as f:
            lines = f.readlines()
        
        h_depth, w_depth = depth_img.shape # 1024x1024
        
        for line in lines:
            parts = line.strip().split()
            if len(parts) < 5: continue # class x y w h
            
            cls_id = int(parts[0])
            x_n, y_n = float(parts[1]), float(parts[2]) # Normalizados 0-1
            
            # A. Mapear a coordenadas DEPTH (1024x1024)
            u = int(x_n * w_depth)
            v = int(y_n * h_depth)
            
            # Clamp (asegurar que está dentro de la imagen)
            u = max(0, min(u, w_depth - 1))
            v = max(0, min(v, h_depth - 1))
            
            # B. Obtener Profundidad (mm -> m)
            z_raw = depth_img[v, u]
            
            # Filtrado simple de ruido (si es 0, buscar vecinos)
            if z_raw == 0:
                kernel = depth_img[max(0,v-2):min(h_depth,v+3), max(0,u-2):min(w_depth,u+3)]
                valid = kernel[kernel > 0]
                if len(valid) > 0: z_raw = np.mean(valid)
                else: continue 

            z_m = z_raw / 1000.0 # mm a metros

            # C. Deproyección 3D
            x_m = (u - self.cx) * z_m / self.fx
            y_m = (v - self.cy) * z_m / self.fy

            # Publicar
            pt = PointStamped()
            pt.header = header
            pt.point.x = float(x_m)
            pt.point.y = float(y_m)
            pt.point.z = float(z_m)
            self.target_pub.publish(pt)
            
            self.get_logger().info(f"🎯 BASURA DETECTADA: Clase {cls_id} -> X:{x_m:.2f}, Y:{y_m:.2f}, Z:{z_m:.2f}m")

def main(args=None):
    rclpy.init(args=args)
    node = BeachCleanerVision()
    node.create_timer(10.0, node.trigger_pipeline) # Disparo cada 10s
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()