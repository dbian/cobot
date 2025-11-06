#!/usr/bin/env python3
"""
机器人脚部舵机控制脚本
使用4个SG90舵机，每个只能前后旋转
"""

import RPi.GPIO as GPIO
import time
import threading

class RobotFootController:
    def __init__(self):
        """
        初始化4个舵机，建议使用以下GPIO引脚：
        - 引脚2, 3: 硬件PWM，提供更平滑的控制
        - 引脚17, 27: 通用GPIO，软件PWM
        """
        # 推荐的4个GPIO引脚 (BCM编号)
        self.servo_pins = {
            'foot1': 18,   # 硬件PWM0
            'foot2': 17,   # 硬件PWM1
            'foot3': 27,   # 软件PWM，稳定
            'foot4': 22    # 软件PWM，稳定
        }
        
        """
        备选方案（如果上述引脚被占用）：
        self.servo_pins = {
            'foot1': 18,  # PWM0
            'foot2': 19,  # PWM1  
            'foot3': 2,   # 备用1
            'foot4': 3    # 备用2
        }
        """
        
        self.servos = {}
        self.current_angles = {}
        
        self.setup_servos()
    
    def setup_servos(self):
        """初始化所有舵机"""
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)
        
        for name, pin in self.servo_pins.items():
            GPIO.setup(pin, GPIO.OUT)
            pwm = GPIO.PWM(pin, 50)  # 50Hz频率
            pwm.start(0)
            self.servos[name] = pwm
            self.current_angles[name] = 90  # 初始化为中间位置
            print(f"{name} 初始化完成 (GPIO {pin})")
        
        time.sleep(0.5)
        self.reset_to_center()
    
    def angle_to_duty_cycle(self, angle):
        """角度转占空比"""
        angle = max(0, min(180, angle))
        return 2.5 + (angle / 180.0) * 10
    
    def set_servo_angle(self, servo_name, angle, delay=0.02):
        """设置单个舵机角度"""
        if servo_name not in self.servos:
            print(f"错误：舵机 {servo_name} 不存在")
            return False
        
        duty_cycle = self.angle_to_duty_cycle(angle)
        self.servos[servo_name].ChangeDutyCycle(duty_cycle)
        self.current_angles[servo_name] = angle
        
        time.sleep(delay)
        # 停止发送信号以避免舵机抖动
        self.servos[servo_name].ChangeDutyCycle(0)
        
        return True
    
    def set_multiple_servos(self, angle_dict, delay=0.02):
        """同时设置多个舵机角度"""
        threads = []
        
        for servo_name, angle in angle_dict.items():
            if servo_name in self.servos:
                thread = threading.Thread(
                    target=self.set_servo_angle,
                    args=(servo_name, angle, delay)
                )
                threads.append(thread)
                thread.start()
        
        for thread in threads:
            thread.join()
    
    def reset_to_center(self):
        """所有舵机复位到中心位置(90度)"""
        print("所有舵机复位到中心位置(90度)")
        for servo_name in self.servos.keys():
            self.set_servo_angle(servo_name, 90)
        time.sleep(0.5)
    
    def walking_sequence(self, step_delay=0.3):
        """行走序列示例"""
        print("开始行走序列...")
        
        # 序列1：抬起脚步
        self.set_multiple_servos({
            'foot1': 60,  # 向前
            'foot2': 120, # 向后
            'foot3': 60,  # 向前
            'foot4': 120  # 向后
        })
        time.sleep(step_delay)
        
        # 序列2：交换脚步
        self.set_multiple_servos({
            'foot1': 120, # 向后
            'foot2': 60,  # 向前
            'foot3': 120, # 向后
            'foot4': 60   # 向前
        })
        time.sleep(step_delay)
        
        # 返回中心位置
        self.reset_to_center()
    
    def get_servo_info(self):
        """获取所有舵机状态"""
        print("\n=== 舵机状态 ===")
        for name, angle in self.current_angles.items():
            pin = self.servo_pins[name]
            print(f"{name} (GPIO {pin}): {angle}°")
    
    def cleanup(self):
        """清理资源"""
        print("清理GPIO资源...")
        for pwm in self.servos.values():
            pwm.stop()
        GPIO.cleanup()

def main():
    robot = RobotFootController()
    
    try:
        while True:
            print("\n=== 机器人脚部控制 ===")
            print("1. 设置单个舵机角度")
            print("2. 设置所有舵机角度")
            print("3. 行走序列测试")
            print("4. 复位到中心")
            print("5. 显示状态")
            print("6. 退出")
            
            choice = input("请选择操作 (1-6): ").strip()
            
            if choice == '1':
                robot.get_servo_info()
                servo_name = input("输入舵机名称 (foot1-foot4): ").strip()
                try:
                    angle = int(input("角度 (0-180): "))
                    robot.set_servo_angle(servo_name, angle)
                except (ValueError, KeyError):
                    print("输入错误")
            
            elif choice == '2':
                try:
                    angle = int(input("所有舵机角度 (0-180): "))
                    angle_dict = {name: angle for name in robot.servos.keys()}
                    robot.set_multiple_servos(angle_dict)
                except ValueError:
                    print("请输入有效角度")
            
            elif choice == '3':
                try:
                    steps = int(input("行走步数: ") or 3)
                    for i in range(steps):
                        print(f"步数 {i+1}/{steps}")
                        robot.walking_sequence()
                except ValueError:
                    print("请输入有效数字")
            
            elif choice == '4':
                robot.reset_to_center()
            
            elif choice == '5':
                robot.get_servo_info()
            
            elif choice == '6':
                break
            
            else:
                print("无效选择")
    
    except KeyboardInterrupt:
        print("\n程序被用户中断")
    
    finally:
        robot.cleanup()

if __name__ == "__main__":
    main()
