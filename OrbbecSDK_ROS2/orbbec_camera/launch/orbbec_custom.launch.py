from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            'usb_port',
            default_value='2-1.1', # Tu puerto confirmado
            description='Puerto USB fisico de la Femto Bolt'),
            
        Node(
            package='orbbec_camera',
            executable='orbbec_camera_node',
            name='camera',
            output='screen',
            parameters=[{
                'usb_port': LaunchConfiguration('usb_port'),
                'device_num': 1,
                
                # Configuración Estándar (Sin Trigger por Hardware/Software forzado)
                'enable_color': True,
                'enable_depth': True,
                'color_width': 1920,
                'color_height': 1080,
                'color_fps': 15,
                'depth_width': 1024,
                'depth_height': 1024,
                'depth_fps': 15,
                
                # Sincronización (CRÍTICA para tu proyecto)
                'enable_sync': True,
                'enable_frame_sync': True,
                
                # Optimizaciones
                'enable_ir': False,
                'enable_point_cloud': False,
                'publish_tf': True,
            }]
        )
    ])