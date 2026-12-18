"""Обёртки над периферией. На ПК (без GPIO) автоматически включается имитация."""
import time

HAS_GPIO = False
try:
    from gpiozero import LED, Button, AngularServo, Device
    try:
        from gpiozero.pins.pigpio import PiGPIOFactory
        Device.pin_factory = PiGPIOFactory()   # аппаратные импульсы -> серво не дрожит
    except Exception:
        pass                                    # иначе lgpio / RPi.GPIO по умолчанию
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


class Servo:
    def __init__(self, pin=C.PIN_SERVO, sim=False):
        self.sim = sim or not HAS_GPIO
        self.angle = C.SERVO_CENTER
        self._d = None
        if not self.sim:
            self._d = AngularServo(
                pin, min_angle=0, max_angle=180,
                min_pulse_width=C.SERVO_MIN_PULSE, max_pulse_width=C.SERVO_MAX_PULSE,
                initial_angle=C.SERVO_CENTER)
        self._last_move = time.time()

    def set_angle(self, a: float):
        a = max(C.SERVO_MIN_ANGLE, min(C.SERVO_MAX_ANGLE, a))
        if abs(a - self.angle) < 0.3:
            return
        self.angle = a
        self._last_move = time.time()
        if self._d:
            self._d.angle = a
        else:
            print(f"[SIM] servo -> {a:.1f} deg")

    def relax(self, idle=1.5):
        """Снять управляющий сигнал, если давно не двигались (убирает дрожание/нагрев)."""
        if self._d and time.time() - self._last_move > idle:
            self._d.value = None

    def center(self):
        self.set_angle(C.SERVO_CENTER)

    def close(self):
        if self._d:
            self._d.close()


class Btn:
    """Кнопка: короткое нажатие -> on_short, удержание >= 1.5 с -> on_long."""
    def __init__(self, on_short, on_long, pin=C.PIN_BUTTON, sim=False):
        self.sim = sim or not HAS_GPIO
        self._d = None
        self._long = False
        if not self.sim:
            self._d = Button(pin, pull_up=True, bounce_time=0.05, hold_time=1.5)
            self._d.when_held = self._held
            self._d.when_released = self._released
        self._on_short, self._on_long = on_short, on_long

    def _held(self):
        self._long = True
        self._on_long()

    def _released(self):
        if not self._long:
            self._on_short()
        self._long = False
