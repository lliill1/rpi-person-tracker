"""Обёртки над периферией. На ПК (без GPIO) автоматически включается имитация."""
import time
from pathlib import Path
import subprocess

HAS_GPIO = False
try:
    from gpiozero import LED, Button, AngularServo, Device
    # Pi 5: gpiozero chooses lgpio; do not start legacy pigpio.
    try:
        _t = LED(0); _t.close()                 # проверка: есть ли реальный GPIO
        HAS_GPIO = True
    except Exception:
        HAS_GPIO = False
except Exception:
    HAS_GPIO = False

import config as C


class Led:
    def __init__(self, pin=C.PIN_LED, sim=False):
        self.sim = sim or not HAS_GPIO
        self.state = False
        self._d = None if self.sim else LED(pin)

    def set(self, on: bool):
        if on == self.state:
            return
        self.state = on
        if self._d:
            self._d.on() if on else self._d.off()
        else:
            print(f"[SIM] LED {'ON' if on else 'OFF'}")


    def close(self):
        if self._d:
            self._d.close()


class HardwareServo:
    """Explicit RP1 PWM0 channel 2 (GPIO18); no silent fallback."""
    def __init__(self, chip):
        mux = subprocess.check_output(['pinctrl', 'get', '18'], text=True)
        if 'PWM0_CHAN2' not in mux:
            raise RuntimeError('GPIO18 not configured for PWM0_CHAN2; check overlay and reboot')
        self.chip = Path(chip)
        self.path = self.chip / 'pwm2'
        self.owned = not self.path.exists()
        if not self.owned:
            raise RuntimeError('pwm2 already exported; release existing PWM first')
        try:
            (self.chip / 'export').write_text('2')
            for _ in range(50):
                if (self.path / 'period').exists(): break
                time.sleep(.02)
            self.write('enable', 0)
            self.write('duty_cycle', 0)
            self.write('period', 20_000_000)
            self._value = None
            self.angle = C.SERVO_CENTER
        except Exception:
            if self.path.exists(): self.close()
            raise

    def write(self, name, value):
        (self.path / name).write_text(str(value))

    @property
    def value(self): return self._value

    @value.setter
    def value(self, v):
        if v is None:
            self.write('enable', 0)
            self._value = None

    @property
    def angle(self): return self._value

    @angle.setter
    def angle(self, a):
        pulse = C.SERVO_MIN_PULSE + a/180*(C.SERVO_MAX_PULSE-C.SERVO_MIN_PULSE)
        self.write('duty_cycle', round(pulse*1e9))
        if self._value is None: self.write('enable', 1)
        self._value = a

    def close(self):
        try: self.write('enable', 0)
        finally: (self.chip / 'unexport').write_text('2')


class Servo:
    def __init__(self, pin=C.PIN_SERVO, sim=False):
        self.sim = sim or not HAS_GPIO
        self.angle = C.SERVO_CENTER
        self._d = None
        if not self.sim and C.PWM_CHIP:
            self._d = HardwareServo(C.PWM_CHIP)
        elif not self.sim:
            self._d = AngularServo(
                pin, min_angle=0, max_angle=180,
                min_pulse_width=C.SERVO_MIN_PULSE, max_pulse_width=C.SERVO_MAX_PULSE,
                initial_angle=C.SERVO_CENTER)
        self._last_move = time.monotonic()

    def set_angle(self, a: float):
        a = max(C.SERVO_MIN_ANGLE, min(C.SERVO_MAX_ANGLE, a))
        if abs(a - self.angle) < 0.3 and (self._d is None or self._d.value is not None):
            return
        self.angle = a
        self._last_move = time.monotonic()
        if self._d is not None:
            self._d.angle = a
        else:
            print(f"[SIM] servo -> {a:.1f} deg")

    def relax(self, idle=None):
        """Снять управляющий сигнал, если давно не двигались (убирает дрожание/нагрев)."""
        idle = C.SERVO_IDLE_SECONDS if idle is None else idle
        if self._d is not None and C.SERVO_RELAX and self._d.value is not None and time.monotonic() - self._last_move > idle:
            self._d.value = None

    def center(self):
        self.set_angle(C.SERVO_CENTER)

    def close(self):
        if self._d is not None:
            self._d.close()


class Btn:
    """Кнопка: короткое нажатие -> on_short, удержание >= 1.5 с -> on_long."""
    def __init__(self, on_short, on_long, pin=C.PIN_BUTTON, sim=False):
        self.sim = sim or not HAS_GPIO
        self._d = None
        self._long = False
        self._on_short, self._on_long = on_short, on_long
        if not self.sim:
            self._d = Button(pin, pull_up=True, bounce_time=0.05, hold_time=1.5)
            self._d.when_held = self._held
            self._d.when_released = self._released

    def close(self):
        if self._d:
            self._d.close()

    def _held(self):
        self._long = True
        self._on_long()

    def _released(self):
        if not self._long:
            self._on_short()
        self._long = False
