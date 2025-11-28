from setuptools import setup

package_name = 'vision_manager'

setup(
    name=package_name,
    version='0.0.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Rodrigo Alexander Aique Zelada',
    maintainer_email='rodrigo.aique@utec.edu.pe',
    description='TODO: Package description',
    license='TODO: License declaration',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'vision_controller_node = vision_manager.vision_controller:main',
            'vision_tester = vision_manager.vision_controller_tester:main',
        ],
    },
)
