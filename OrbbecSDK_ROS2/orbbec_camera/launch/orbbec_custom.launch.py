from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            'usb_port',
            default_value='2-1.1',
            description='Puerto USB fisico de la Femto Bolt'),
            
        Node(
            package='orbbec_camera',
            executable='orbbec_camera_node',
            name='camera',
            output='screen',
            parameters=[{
                'usb_port': LaunchConfiguration('usb_port'),
                'device_num': 1,
                
                # --- CONFIGURACIÓN HIGH-RES "BYPASS" ---
                # Desactivamos alineación interna para no cargar la CPU/Driver
                'depth_registration': False, 
                'enable_publish_extrinsic': False, # Limpieza de tópicos
                
                # COLOR: Full HD para máxima detección YOLO
                'enable_color': True,
                'color_width': 1920,
                'color_height': 1080,
                'color_fps': 15,
        
                # DEPTH: 1MP Cuadrado para máxima densidad de puntos
                'enable_depth': True,
                'depth_width': 1024,
                'depth_height': 1024,
                'depth_fps': 15,
                
                # Sincronización Temporal (Hardware Sync)
                'enable_sync': True,
                'enable_frame_sync': True,
                
                # Otros
                'enable_ir': False,
                'enable_point_cloud': False,
                'publish_tf': True,
            }]
        )
    ])