"""Проверка периферии по отдельности (запускать после проверки схемы преподавателем)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hardware import Led, Servo, Btn

led, servo = Led(), Servo()
print("1) Светодиод: 3 вспышки")
for _ in range(3):
    led.set(True); time.sleep(0.4); led.set(False); time.sleep(0.4)
print("2) Серво: 90 -> 30 -> 150 -> 90")
for a in (90, 30, 150, 90):
    servo.set_angle(a); time.sleep(1)
servo.relax(0)
print("3) Кнопка (10 с): короткое нажатие - переключает LED, длинное - печатает LONG")
b = Btn(lambda: (print("SHORT"), led.set(not led.state)), lambda: print("LONG"))
time.sleep(10)
led.set(False); servo.close()
