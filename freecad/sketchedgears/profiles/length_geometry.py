"""Approximate open-belt centre distance as one ordinary length expression."""
import math

INPUT_KEYS = ('pitch', 'belt_teeth', 'wheel_one_teeth', 'wheel_two_teeth')


def centre_distance(values):
    pitch, belt, one, two = values[:4]
    adjustment = values[4] if len(values) == 5 else 0
    if not math.isfinite(adjustment):
        raise ValueError('Length Adjustment must be a finite length.')
    if not math.isfinite(pitch) or pitch <= 0:
        raise ValueError('Pitch must be a positive length.')
    for label, count in (('Belt', belt), ('Pulley 1', one), ('Pulley 2', two)):
        if not math.isfinite(count) or count <= 0 or int(count) != count:
            raise ValueError(label+' Number Of Teeth must be a positive integer.')
    free = belt-(one+two)/2
    discriminant = free*free-2*((two-one)/math.pi)**2
    if free <= 0 or discriminant < 0:
        raise ValueError('The belt is too short for these pulleys.')
    result = pitch/4*(free+math.sqrt(discriminant))
    if result < pitch*(one+two)/(2*math.pi):
        raise ValueError('The belt is too short: the pulley pitch circles would overlap.')
    adjusted = result+adjustment
    if adjusted <= 0 or adjusted < pitch*(one+two)/(2*math.pi):
        raise ValueError('Length Adjustment places the pulley pitch circles too close together.')
    return adjusted


def length_expression(expressions):
    pitch, belt, one, two = (f'({expressions[key]})' for key in INPUT_KEYS)
    free = f'({belt}-({one}+{two})/2)'
    base = f'{pitch}/4*({free}+sqrt({free}^2-2*(({two}-{one})/PI)^2))'
    return f'({base})+({expressions["adjustment"]})' if 'adjustment' in expressions else base
