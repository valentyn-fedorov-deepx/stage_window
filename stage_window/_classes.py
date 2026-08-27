"""Detection class ids, copied from cv_common/global_config.yaml.

Embedded so this module needs neither cv_common nor the yaml on disk - the
proven pieces have no other dependency on that package, and cv_common drags in
torch, cv2 and the yolo code through its __init__ chain.
"""

ID_TO_CLASS = {
    0: 'person',
    1: 'cone',
    2: 'airplane',
    3: 'beltloader',
    4: 'gse',
    5: 'pushback',
    6: 'airplane_wing',
    7: 'airplane_engine',
    8: 'airplane_tail',
    9: 'airplane_nose',
    10: 'safety_vest',
    11: 'camera_holder',
    12: 'tow_bar',
    13: 'fuel_truck',
    14: 'trailer',
    15: 'ladder',
    16: 'wing_cone',
    17: 'engine_cone',
    18: 'tail_cone',
    19: 'front_wheel',
    20: 'back_wheel',
    21: 'front_door',
    22: 'back_door',
    23: 'beltloader_cone',
    24: 'air_conditioning',
    25: 'chock',
    26: 'roi',
    27: 'wand',
    28: 'safety_zone',
    29: 'obstacle',
    30: 'side_obstacle',
    31: 'vehicle',
}

CLASS_TO_ID = {v: k for k, v in ID_TO_CLASS.items()}
