#!/usr/bin/env python3
"""
机器人脚部舵机控制脚本（含改进行走逻辑）
适配 Raspberry Pi 3B 引脚：18,17,27,22
使用对角交替步态 + 非对称速度 + 重心移位 + 力矩短暂释放（在单自由度条件下尽量实现净前进）
"""

import RPi.GPIO as GPIO
import time
import threading

class RobotFootController:
    def __init__(self):
        # Pi 3B 兼容的引脚方案（BCM）
        self.servo_pins = {
            'foot1': 18,  # 硬件PWM0
            'foot2': 17,
            'foot3': 27,
            'foot4': 22
        }

        self.servos = {}
        # 记录"物理角度"（发给PWM的角度）
        self.current_angles = {}

        # 逻辑角度定义（不随安装方向变化）
        self.center_angle = 90     # 逻辑中心角
        self.forward_angle = 60    # 逻辑向前（小于中心）
        self.back_angle = 120      # 逻辑向后（大于中心）

        # 舵机安装方向映射：+1 同向，-1 镜像
        # 如发现某只脚前后反了，把对应值从 1 改 -1 或反之
        self.dir_map = {
            'foot1': 1,
            'foot2': -1,
            'foot3': 1,
            'foot4': -1,
        }

        # 每只脚的左右归属，用于移重（按你的机械布局调整）
        # 例如：foot1/foot3 在右侧，foot2/foot4 在左侧
        self.side_map = {
            'foot1': 'right',
            'foot2': 'left',
            'foot3': 'right',
            'foot4': 'left',
        }

        # 行走参数（可调）
        self.lift_offset = 66       # 移重幅度（逻辑角度，越大重心越明显移向支撑侧）
        self.step_speed = 0.01      # 单步平滑延时（基础）
        self.step_resolution = 8    # 单步平滑插值

        # 非对称步态控制参数（重点）
        self.swing_fast_steps = 4         # 摆动相步数（越小越快）
        self.swing_fast_delay = 0.015     # 摆动相每小步延时（越小越快）
        self.stance_push_deg = 10         # 支撑相每半步向后推进的最大角度增量（逻辑角度）
        self.stance_steps = 10            # 支撑相细分步数（越大越慢）
        self.stance_delay = 0.03          # 支撑相每小步延时（越大越慢）
        self.settle_time = 0.05           # 移重后的稳定时间
        self.release_time = 0.04          # 摆动结束后短暂释放力矩的时间

        self.setup_servos()

    # ---------- 角度映射：逻辑 <-> 物理 ----------
    def logical_to_physical(self, servo_name, logical_angle):
        d = self.dir_map.get(servo_name, 1)
        # 围绕中心做镜像映射
        physical = self.center_angle + d * (logical_angle - self.center_angle)
        return max(0, min(180, physical))

    def physical_to_logical(self, servo_name, physical_angle):
        d = self.dir_map.get(servo_name, 1)
        logical = self.center_angle + d * (physical_angle - self.center_angle)
        return max(0, min(180, logical))

    def get_current_angle_logical(self, servo_name):
        phys = self.current_angles.get(servo_name, self.center_angle)
        return self.physical_to_logical(servo_name, phys)

    # ---------- 硬件控制 ----------
    def setup_servos(self):
        """初始化所有舵机"""
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)

        for name, pin in self.servo_pins.items():
            GPIO.setup(pin, GPIO.OUT)
            pwm = GPIO.PWM(pin, 50)  # 50Hz频率
            pwm.start(0)
            self.servos[name] = pwm
            # 物理角初始化为中心对应的物理角
            self.current_angles[name] = self.logical_to_physical(name, self.center_angle)
            print(f"{name} 初始化完成 (GPIO {pin})")

        time.sleep(0.5)
        self.reset_to_center()

    def angle_to_duty_cycle(self, angle):
        """角度转占空比（物理角）"""
        angle = max(0, min(180, angle))
        return 2.5 + (angle / 180.0) * 10

    def set_servo_angle(self, servo_name, physical_angle, delay=0.02):
        """设置单个舵机物理角度（即时到目标）"""
        if servo_name not in self.servos:
            print(f"错误：舵机 {servo_name} 不存在")
            return False

        duty_cycle = self.angle_to_duty_cycle(physical_angle)
        self.servos[servo_name].ChangeDutyCycle(duty_cycle)
        self.current_angles[servo_name] = physical_angle

        time.sleep(delay)
        # 停止发送信号以避免舵机抖动
        self.servos[servo_name].ChangeDutyCycle(0)
        return True

    def set_servo_angle_logical(self, servo_name, logical_angle, delay=0.02):
        """设置单个舵机逻辑角度"""
        physical = self.logical_to_physical(servo_name, logical_angle)
        return self.set_servo_angle(servo_name, physical, delay=delay)

    def set_servo_smooth(self, servo_name, target_physical_angle, steps=None, step_delay=None):
        """平滑过渡到目标物理角度"""
        if servo_name not in self.servos:
            return False
        if steps is None:
            steps = self.step_resolution
        if step_delay is None:
            step_delay = self.step_speed

        start = self.current_angles.get(servo_name, self.center_angle)
        target = max(0, min(180, target_physical_angle))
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

    def set_servo_smooth_logical(self, servo_name, target_logical_angle, steps=None, step_delay=None):
        """平滑过渡到目标逻辑角度"""
        physical = self.logical_to_physical(servo_name, target_logical_angle)
        return self.set_servo_smooth(servo_name, physical, steps=steps, step_delay=step_delay)

    def set_multiple_servos_smooth_logical(self, angle_dict, steps=None, step_delay=None):
        """并行平滑控制多个舵机（逻辑角度，线程同步）"""
        threads = []
        for servo_name, logical_angle in angle_dict.items():
            if servo_name in self.servos:
                t = threading.Thread(
                    target=self.set_servo_smooth_logical,
                    args=(servo_name, logical_angle, steps, step_delay)
                )
                threads.append(t)
                t.start()
        for t in threads:
            t.join()

    def reset_to_center(self):
        """所有舵机复位到逻辑中心位置(90度)"""
        print("所有舵机复位到中心位置(90度)")
        for servo_name in self.servos.keys():
            self.set_servo_smooth_logical(servo_name, self.center_angle)
        time.sleep(0.3)

    def release_torque(self, servo_names, duration=None):
        """短暂释放力矩：将 PWM 置 0 一小段时间，降低与地面摩擦"""
        if duration is None:
            duration = self.release_time
        for name in servo_names:
            try:
                self.servos[name].ChangeDutyCycle(0)
            except Exception:
                pass
        time.sleep(duration)

    # ---------- 高层步态逻辑 ----------
    def shift_weight(self, direction='right'):
        """
        模拟重心偏移（在逻辑角度空间进行，避免与镜像方向冲突）
        direction: 'right' 或 'left'
        右移重：右侧两脚逻辑角向后（+lift_offset），左侧逻辑角向前（-lift_offset）
        """
        adjustments = {}
        for name in self.servos.keys():
            side = self.side_map.get(name, 'left')
            cur_logical = self.get_current_angle_logical(name)
            if direction == 'right':
                if side == 'right':
                    target = cur_logical + self.lift_offset
                else:
                    target = cur_logical - self.lift_offset
            else:
                if side == 'left':
                    target = cur_logical + self.lift_offset
                else:
                    target = cur_logical - self.lift_offset
            # 限幅在 [forward, back]
            target = max(self.forward_angle, min(self.back_angle, target))
            adjustments[name] = target

        self.set_multiple_servos_smooth_logical(adjustments, steps=4, step_delay=self.step_speed)

    def move_stance_towards_back(self, legs, max_delta_deg=None, steps=None, step_delay=None):
        """
        支撑相：将给定腿朝 back_angle 方向缓慢推进一个小幅度（逻辑角度）
        不一次性到 back，而是限制最大增量，形成“慢后推”
        """
        if max_delta_deg is None:
            max_delta_deg = self.stance_push_deg
        if steps is None:
            steps = self.stance_steps
        if step_delay is None:
            step_delay = self.stance_delay

        for name in legs:
            cur = self.get_current_angle_logical(name)
            target = min(self.back_angle, cur + max_delta_deg)
            self.set_servo_smooth_logical(name, target, steps=steps, step_delay=step_delay)

    def swing_legs_forward_fast(self, legs, steps=None, step_delay=None, release=True):
        """
        摆动相：将给定对角腿快速摆到 forward_angle
        可选在结束后短暂释放力矩，降低摩擦（没有垂直抬腿时的折中）
        """
        if steps is None:
            steps = self.swing_fast_steps
        if step_delay is None:
            step_delay = self.swing_fast_delay

        targets = {name: self.forward_angle for name in legs}
        self.set_multiple_servos_smooth_logical(targets, steps=steps, step_delay=step_delay)

        if release:
            self.release_torque(legs, duration=self.release_time)

    def walking_sequence(self,
                         steps=6,
                         step_delay=None  # 兼容旧接口（无实际使用，可忽略）
                         ):
        """
        改进行走序列（非对称对角步态）：
        半周期 A：移重到 B 侧 -> A 快前摆 -> B 慢后推
        半周期 B：移重到 A 侧 -> B 快前摆 -> A 慢后推
        注：不在每个半周期完全复位中心，避免抵消推进。
        """
        print("开始改进行走序列(非对称对角步态)...")
        diagA = ('foot1', 'foot3')  # 对角组 A（按你的布局可调整）
        diagB = ('foot2', 'foot4')  # 对角组 B

        # 初始将所有腿拉到逻辑中心附近，避免一开始就顶到行程端
        self.reset_to_center()

        for i in range(steps):
            # 半周期 1：A 摆动，B 支撑
            # 移重到 B 侧（假设 diagB 是主要支撑），以便 A 摆动时摩擦减小
            # 这里使用 'right'/'left' 的选择与 side_map/diag 分布有关
            # 经验：如果 diagA 包含较多 'right'，则先 shift 到 'left'，反之亦然
            # 以当前默认 side_map，diagA(foot1,3) 在 right 边较多 -> 先左移重
            self.shift_weight(direction='left')
            time.sleep(self.settle_time)

            # A 快速前摆（释放力矩以便“滑行”复位）
            self.swing_legs_forward_fast(diagA, release=True)

            # B 慢慢后推一点，产生推进
            self.move_stance_towards_back(diagB)

            # 半周期 2：B 摆动，A 支撑
            self.shift_weight(direction='right')
            time.sleep(self.settle_time)

            self.swing_legs_forward_fast(diagB, release=True)
            self.move_stance_towards_back(diagA)

        print("行走序列结束（如仍原地，建议增加单向摩擦或增加抬腿自由度）")

    def get_servo_info(self):
        """获取所有舵机状态"""
        print("\n=== 舵机状态 ===")
        for name, phys_angle in self.current_angles.items():
            pin = self.servo_pins[name]
            log_angle = self.get_current_angle_logical(name)
            print(f"{name} (GPIO {pin}): 逻辑 {log_angle:.1f}° | 物理 {phys_angle:.1f}° | dir {self.dir_map.get(name,1)} | side {self.side_map.get(name,'?')}")

    def cleanup(self):
        """清理资源"""
        print("清理GPIO资源...")
        for pwm in self.servos.values():
            pwm.stop()
        GPIO.cleanup()

# 交互式 main
def main():
    robot = RobotFootController()

    try:
        while True:
            print("\n=== 机器人脚部控制 ===")
            print("1. 设置单个舵机角度(逻辑)")
            print("2. 设置所有舵机角度(逻辑)")
            print("3. 行走序列测试（非对称对角步态）")
            print("4. 复位到中心")
            print("5. 显示状态")
            print("6. 退出")

            choice = input("请选择操作 (1-6): ").strip()

            if choice == '1':
                robot.get_servo_info()
                servo_name = input("输入舵机名称 (foot1-foot4): ").strip()
                try:
                    angle = int(input("逻辑角度 (0-180, 中心=90): "))
                    robot.set_servo_angle_logical(servo_name, angle)
                except (ValueError, KeyError):
                    print("输入错误")

            elif choice == '2':
                try:
                    angle = int(input("所有舵机逻辑角度 (0-180, 中心=90): "))
                    angle_dict = {name: angle for name in robot.servos.keys()}
                    robot.set_multiple_servos_smooth_logical(angle_dict)
                except ValueError:
                    print("请输入有效角度")

            elif choice == '3':
                try:
                    steps = int(input("行走步数 (默认6): ") or 6)
                    robot.walking_sequence(steps=steps)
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
