#!/usr/bin/env python3
"""
机器人脚部舵机控制脚本
适配 Raspberry Pi 3B 引脚：18,17,27,22

新增：简单对角移动
- 左前(LF)+右后(RR) 一起前摆
- 右前(RF)+左后(LR) 一起后摆
随后交换
"""

import RPi.GPIO as GPIO
import time
import threading

class RobotFootController:
    def __init__(self):
        # Pi 3B 兼容的引脚方案（BCM）
        self.servo_pins = {
            'foot1': 18,  # 硬件PWM0 (推荐主力)
            'foot2': 17,
            'foot3': 27,
            'foot4': 22
        }

        self.servos = {}
        self.current_angles = {}

        # 行走参数（可调）
        self.forward_angle = 60    # 向前摆动角度（减小角度 = 向前，视舵机构方向而定）
        self.back_angle = 120      # 向后摆动角度
        self.center_angle = 90     # 中心角
        self.lift_offset = 8       # 抬起时给对侧支撑腿的小偏移量（用于移重）
        self.step_speed = 0.02     # 平滑插值时每小步的延时
        self.step_resolution = 8   # 平滑插值步数（越大越平滑）

        # 脚位布局映射（请按你的实际连接调整）
        # 假设：RF=foot1, LF=foot2, RR=foot3, LR=foot4
        # 如果你的实际并非如此，只需修改这4行映射，不需要改下面的逻辑
        self.foot_layout = {
            'RF': 'foot1',  # 右前 Right Front
            'LF': 'foot4',  # 左前 Left  Front
            'RR': 'foot3',  # 右后 Right Rear
            'LR': 'foot2',  # 左后 Left  Rear
        }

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
            self.current_angles[name] = self.center_angle  # 初始化为中间位置
            print(f"{name} 初始化完成 (GPIO {pin})")

        time.sleep(0.5)
        self.reset_to_center()

    def angle_to_duty_cycle(self, angle):
        """角度转占空比"""
        angle = max(0, min(180, angle))
        return 2.5 + (angle / 180.0) * 10

    def set_servo_angle(self, servo_name, angle, delay=0.02):
        """设置单个舵机角度（即时跳到目标）"""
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

    def set_servo_smooth(self, servo_name, target_angle, steps=None, step_delay=None):
        """平滑过渡到目标角度（逐步移动以得到平滑步态）"""
        if servo_name not in self.servos:
            return False
        if steps is None:
            steps = self.step_resolution
        if step_delay is None:
            step_delay = self.step_speed

        start = self.current_angles.get(servo_name, self.center_angle)
        target = max(0, min(180, target_angle))
        if steps <= 1:
            return self.set_servo_angle(servo_name, target, delay=step_delay)

        delta = (target - start) / steps
        angle = start
        for _ in range(steps):
            angle += delta
            duty = self.angle_to_duty_cycle(angle)
            self.servos[servo_name].ChangeDutyCycle(duty)
            self.current_angles[servo_name] = angle
            time.sleep(step_delay)
            self.servos[servo_name].ChangeDutyCycle(0)
        # ensure exact final
        self.set_servo_angle(servo_name, target, delay=0.01)
        return True

    def set_multiple_servos_smooth(self, angle_dict, steps=None, step_delay=None):
        """并行平滑控制多个舵机（使用线程同步）"""
        threads = []
        for servo_name, angle in angle_dict.items():
            if servo_name in self.servos:
                t = threading.Thread(
                    target=self.set_servo_smooth,
                    args=(servo_name, angle, steps, step_delay)
                )
                threads.append(t)
                t.start()
        for t in threads:
            t.join()

    def reset_to_center(self):
        """所有舵机复位到中心位置(90度)"""
        print("所有舵机复位到中心位置(90度)")
        for servo_name in self.servos.keys():
            self.set_servo_smooth(servo_name, self.center_angle)
        time.sleep(0.3)

    def shift_weight(self, direction='right'):
        """
        模拟重心偏移：通过将一侧的支撑腿微微向后/向前调整来把重心偏向另一侧。
        direction: 'right' 或 'left'
        """
        if direction == 'right':
            # 偏右：让右侧两脚稍微靠后，左侧微微靠前，便于抬右侧脚
            adjustments = {
                'foot1': self.current_angles['foot1'] - self.lift_offset,
                'foot2': self.current_angles['foot2'] + self.lift_offset,
                'foot3': self.current_angles['foot3'] - self.lift_offset,
                'foot4': self.current_angles['foot4'] + self.lift_offset,
            }
        else:
            # 偏左（相反）
            adjustments = {
                'foot1': self.current_angles['foot1'] + self.lift_offset,
                'foot2': self.current_angles['foot2'] - self.lift_offset,
                'foot3': self.current_angles['foot3'] + self.lift_offset,
                'foot4': self.current_angles['foot4'] - self.lift_offset,
            }
        # 平滑应用微调
        self.set_multiple_servos_smooth(adjustments, steps=4, step_delay=self.step_speed)

    def step_leg_pair(self, pair, forward=True):
        """
        让一对对角腿同时摆动（抬+前摆 或 后摆+放下）
        pair: tuple/list of servo names, e.g. ('foot1','foot3')
        forward: True -> 摆向 forward_angle（前摆）； False -> 摆向 back_angle（回位/后摆）
        """
        if forward:
            target_angles = {
                pair[0]: self.forward_angle,
                pair[1]: self.forward_angle
            }
        else:
            target_angles = {
                pair[0]: self.back_angle,
                pair[1]: self.back_angle
            }
        # 同步平滑执行
        self.set_multiple_servos_smooth(target_angles)

    def walking_sequence(self, steps=3, step_delay=0.12):
        """
        原有行走序列（交替对角步态，含移重）
        """
        print("开始改进行走序列...")
        diagA = ('foot1', 'foot3')  # 对角组 A
        diagB = ('foot2', 'foot4')  # 对角组 B

        for i in range(steps):
            self.shift_weight(direction='right')
            time.sleep(0.04)
            self.step_leg_pair(diagA, forward=True)
            time.sleep(step_delay)
            self.step_leg_pair(diagA, forward=False)
            self.reset_to_center()
            time.sleep(step_delay)

            self.shift_weight(direction='left')
            time.sleep(0.04)
            self.step_leg_pair(diagB, forward=True)
            time.sleep(step_delay)
            self.step_leg_pair(diagB, forward=False)
            self.reset_to_center()
            time.sleep(step_delay)

        print("行走序列结束")

    # =========================
    # 简单对角移动（按你的需求）
    # =========================
    def diagonal_simple_move(self, cycles=6, hold_time=0.15):
        """
        简单对角移动：
        - 左前(LF)+右后(RR) 一起前摆（到 forward_angle）
        - 右前(RF)+左后(LR) 一起后摆（到 back_angle）
        保持一段时间，然后交换
        """
        print("开始简单对角移动：LF+RR 前摆，RF+LR 后摆（随后交换）")

        LF = self.foot_layout.get('LF', 'foot2')
        RF = self.foot_layout.get('RF', 'foot1')
        LR = self.foot_layout.get('LR', 'foot4')
        RR = self.foot_layout.get('RR', 'foot3')

        for i in range(cycles):
            # 姿态1：LF+RR -> forward, RF+LR -> back
            pose1 = {
                LF: self.forward_angle,
                RR: self.forward_angle,
                RF: self.back_angle,
                LR: self.back_angle
            }
            self.set_multiple_servos_smooth(pose1, steps=self.step_resolution, step_delay=self.step_speed)
            time.sleep(hold_time)

            # 姿态2：交换
            pose2 = {
                LF: self.back_angle,
                RR: self.back_angle,
                RF: self.forward_angle,
                LR: self.forward_angle
            }
            self.set_multiple_servos_smooth(pose2, steps=self.step_resolution, step_delay=self.step_speed)
            time.sleep(hold_time)

        print("简单对角移动结束")

    def get_servo_info(self):
        """获取所有舵机状态"""
        print("\n=== 舵机状态 ===")
        for name, angle in self.current_angles.items():
            pin = self.servo_pins[name]
            print(f"{name} (GPIO {pin}): {angle:.1f}°")
        print(f"\n脚位布局映射: RF={self.foot_layout['RF']} LF={self.foot_layout['LF']} RR={self.foot_layout['RR']} LR={self.foot_layout['LR']}")

    def cleanup(self):
        """清理资源"""
        print("清理GPIO资源...")
        for pwm in self.servos.values():
            pwm.stop()
        GPIO.cleanup()

# 下面是与原脚本一样的交互式 main（增加简单对角移动入口）
def main():
    robot = RobotFootController()

    try:
        while True:
            print("\n=== 机器人脚部控制 ===")
            print("1. 设置单个舵机角度")
            print("2. 设置所有舵机角度")
            print("3. 简单对角移动（LF+RR 前，RF+LR 后；随后交换）")
            print("4. 复位到中心")
            print("5. 显示状态")
            print("6. 退出")
            print("7. 原行走序列测试（含移重）")

            choice = input("请选择操作 (1-7): ").strip()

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
                    robot.set_multiple_servos_smooth(angle_dict)
                except ValueError:
                    print("请输入有效角度")

            elif choice == '3':
                try:
                    cycles = int(input("循环次数 (默认6): ") or 6)
                    hold = input("每个姿态保持时间秒 (默认0.15): ").strip()
                    hold_time = float(hold) if hold else 0.15
                    robot.diagonal_simple_move(cycles=cycles, hold_time=hold_time)
                except ValueError:
                    print("请输入有效数字")

            elif choice == '4':
                robot.reset_to_center()

            elif choice == '5':
                robot.get_servo_info()

            elif choice == '6':
                break

            elif choice == '7':
                try:
                    steps = int(input("行走步数 (默认3): ") or 3)
                    speed = input("步速 step_delay (秒, 默认0.12): ").strip()
                    step_delay = float(speed) if speed else 0.12
                    robot.walking_sequence(steps=steps, step_delay=step_delay)
                except ValueError:
                    print("请输入有效数字")

            else:
                print("无效选择")

    except KeyboardInterrupt:
        print("\n程序被用户中断")

    finally:
        robot.cleanup()

if __name__ == "__main__":
    main()
