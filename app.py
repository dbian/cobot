#!/usr/bin/env python3
"""
SG90舵机控制脚本
适用于树莓派
舵机角度范围：0-180度
"""

import RPi.GPIO as GPIO
import time
import sys

class SG90Servo:
    def __init__(self, pin=18, frequency=50):
        """
        初始化舵机
        
        参数:
            pin: 舵机信号线连接的GPIO引脚 (BCM编号)
            frequency: PWM频率，SG90通常使用50Hz
        """
        self.pin = pin
        self.frequency = frequency
        self.current_angle = 0
        
        # 设置GPIO模式
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(self.pin, GPIO.OUT)
        
        # 创建PWM实例
        self.pwm = GPIO.PWM(self.pin, self.frequency)
        self.pwm.start(0)
        
        print(f"SG90舵机已初始化，使用GPIO {self.pin}")
    
    def angle_to_duty_cycle(self, angle):
        """
        将角度转换为占空比
        
        SG90舵机：
        - 0度: 2.5% 占空比 (0.5ms脉冲)
        - 90度: 7.5% 占空比 (1.5ms脉冲)
        - 180度: 12.5% 占空比 (2.5ms脉冲)
        """
        # 确保角度在0-180度范围内
        angle = max(0, min(180, angle))
        
        # 计算占空比
        min_duty = 2.5   # 0度时的占空比
        max_duty = 12.5  # 180度时的占空比
        duty_cycle = min_duty + (angle / 180.0) * (max_duty - min_duty)
        
        return duty_cycle
    
    def set_angle(self, angle):
        """
        设置舵机角度
        
        参数:
            angle: 目标角度 (0-180度)
        """
        if angle < 0 or angle > 180:
            print("错误：角度必须在0-180度之间")
            return False
        
        duty_cycle = self.angle_to_duty_cycle(angle)
        self.pwm.ChangeDutyCycle(duty_cycle)
        self.current_angle = angle
        
        print(f"舵机已旋转到 {angle} 度")
        return True
    
    def sweep(self, start_angle=0, end_angle=180, step=10, delay=0.05):
        """
        舵机扫掠运动（测试用）
        
        参数:
            start_angle: 起始角度
            end_angle: 结束角度
            step: 步进角度
            delay: 每一步的延迟时间
        """
        print(f"开始扫掠运动: {start_angle}° -> {end_angle}°")
        
        if start_angle <= end_angle:
            # 正向扫掠
            for angle in range(start_angle, end_angle + 1, step):
                self.set_angle(angle)
                time.sleep(delay)
        else:
            # 反向扫掠
            for angle in range(start_angle, end_angle - 1, -step):
                self.set_angle(angle)
                time.sleep(delay)
    
    def get_current_angle(self):
        """获取当前角度"""
        return self.current_angle
    
    def cleanup(self):
        """清理GPIO资源"""
        self.pwm.stop()
        GPIO.cleanup()
        print("GPIO资源已清理")

def main():
    # 创建舵机实例，使用GPIO 18
    servo = SG90Servo(pin=18)
    
    try:
        while True:
            print("\n=== SG90舵机控制 ===")
            print("1. 设置角度")
            print("2. 扫掠测试")
            print("3. 显示当前角度")
            print("4. 退出")
            
            choice = input("请选择操作 (1-4): ").strip()
            
            if choice == '1':
                try:
                    angle = float(input("请输入角度 (0-180): "))
                    servo.set_angle(angle)
                except ValueError:
                    print("错误：请输入有效的数字")
            
            elif choice == '2':
                try:
                    start = int(input("起始角度 (默认0): ") or 0)
                    end = int(input("结束角度 (默认180): ") or 180)
                    cycles = int(input("循环次数 (默认1): ") or 1)
                    
                    for i in range(cycles):
                        print(f"循环 {i+1}/{cycles}")
                        servo.sweep(start, end)
                        time.sleep(0.5)
                        servo.sweep(end, start)
                        time.sleep(0.5)
                        
                except ValueError:
                    print("错误：请输入有效的数字")
            
            elif choice == '3':
                print(f"当前角度: {servo.get_current_angle()}°")
            
            elif choice == '4':
                print("退出程序")
                break
            
            else:
                print("无效选择，请重新输入")
    
    except KeyboardInterrupt:
        print("\n程序被用户中断")
    
    finally:
        servo.cleanup()

if __name__ == "__main__":
    main()
