"""Все настройки проекта в одном месте."""

# ---------- GPIO (нумерация BCM, не номера физических пинов!) ----------
PIN_SERVO = 18      # физ. пин 12, аппаратный PWM0. Сигнал серво (3.3 В)
PIN_LED = 23        # физ. пин 16. Управляет базой транзистора BC547 через 1 кОм
PIN_BUTTON = 24     # физ. пин 18. Кнопка между GPIO24 и GND (внутренняя подтяжка к 3.3 В)

# ---------- Серво ----------
SERVO_MIN_ANGLE = 20      # механические ограничения, чтобы не упираться в упоры
SERVO_MAX_ANGLE = 160
SERVO_CENTER = 90
SERVO_MIN_PULSE = 0.5e-3  # SG90: 0.5..2.4 мс
SERVO_MAX_PULSE = 2.4e-3
SERVO_INVERT = False      # True, если камера поворачивается в «неправильную» сторону

# ---------- Камера ----------
CAMERA_INDEX = 0
FRAME_W, FRAME_H = 640, 480        # захват


# ---------- Слежение (П-регулятор) ----------


# ---------- Детекторы ----------

MODELS_DIR = "models"
MOBILENET_PROTO = "MobileNetSSD_deploy.prototxt"
MOBILENET_MODEL = "MobileNetSSD_deploy.caffemodel"


# ---------- Сеть ----------
HTTP_HOST = "0.0.0.0"
HTTP_PORT = 8000

# Стабилизация: движение только после свежего подтверждения детектора.
DETECTOR_DEFAULT = 'face'
PROC_W, PROC_H = 640, 480
MOBILENET_CONF = 0.45
CAMERA_FORMAT = 'YUYV'
CAMERA_FPS = 15
DEADZONE = 0.10
MOVE_START = 0.16
MAX_STEP = 2.0
MOVE_GAIN = 4.0
MOVE_INTERVAL = 0.55
SETTLE_TIME = 0.40
DETECT_INTERVAL = 0.10
CONFIRM_FRAMES = 3
LOST_TIMEOUT = 1.2
SMOOTH_ALPHA = 0.35
SERVO_RELAX = False  # True только если механика удерживает камеру без питания сигнала

YUNET_MODEL = "face_detection_yunet_2023mar.onnx"
FACE_CONF = 0.75
FACE_NMS = 0.3

MIN_STEP = 0.4
SERVO_IDLE_SECONDS = 0.45

PWM_CHIP = None  # optional explicit RP1 PWM0 sysfs controller
