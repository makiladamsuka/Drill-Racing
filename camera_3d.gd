extends Camera3D

@export var target_path: NodePath
@export var follow_smoothing: float = 8.0

@export_group("Look-Ahead")
@export var look_ahead_time: float = 0.25    # Seconds ahead of car velocity to shift camera
@export var max_look_ahead: float = 8.0      # Max distance ahead in meters
@export var look_ahead_smoothing: float = 5.0

@export_group("Dynamic Zoom")
@export var idle_zoom_distance: float = 0.68 # Distance multiplier when idle/stopped (lower = closer)
@export var zoom_out_distance: float = 0.22  # Extra pull-back multiplier at top speed
@export var idle_fov_offset: float = -6.0    # Slightly tighter FOV when idle/slow
@export var zoom_out_fov: float = 16.0       # Extra FOV when accelerating / at top speed
@export var zoom_smoothing: float = 4.5

@export_group("Jiggle & Shake")
@export var accel_jiggle: float = 0.0008     # Ultra-minimal rumble when fast or accelerating
@export var turn_jiggle: float = 0.0
@export var shake_decay: float = 5.0

var _target: Node3D
var _offset: Vector3
var _base_fov: float
var _base_rotation: Vector3
var _prev_speed: float = 0.0
var _prev_yaw: float = 0.0
var _look_ahead: Vector3 = Vector3.ZERO
var _shake_strength: float = 0.0
var _time: float = 0.0


func _ready() -> void:
	# Preserve whatever FOV, position offset, and angle you set in the 3D editor!
	_base_fov = fov
	_base_rotation = rotation
	if target_path != NodePath():
		_target = get_node_or_null(target_path) as Node3D
	if _target != null:
		_offset = global_position - _target.global_position
		_prev_yaw = _target.global_rotation.y


func add_shake(amount: float) -> void:
	_shake_strength = minf(_shake_strength + amount, 1.5)


func _process(delta: float) -> void:
	if _target == null:
		return

	_time += delta

	# Read speed and acceleration from CharacterBody3D target
	var vel := Vector3.ZERO
	if "velocity" in _target:
		vel = _target.velocity
	var speed := Vector2(vel.x, vel.z).length()
	var max_spd := float(_target.get("max_speed")) if "max_speed" in _target else 28.0
	var speed_ratio := clampf(speed / maxf(max_spd, 0.1), 0.0, 1.0)
	var accel_amount := clampf((speed - _prev_speed) / maxf(delta * 20.0, 0.001), 0.0, 1.0)
	_prev_speed = speed

	# Measure turning rate from target yaw change
	var cur_yaw := _target.global_rotation.y
	var yaw_rate := absf(angle_difference(_prev_yaw, cur_yaw)) / maxf(delta, 0.001)
	_prev_yaw = cur_yaw
	var turn_amount := clampf(yaw_rate / 2.5, 0.0, 1.0)

	# 1. Zoom in close when idle/slow; smoothly zoom out on acceleration/speed
	var zoom_t := clampf(speed_ratio * 0.85 + accel_amount * 0.25, 0.0, 1.0)
	var target_fov := _base_fov + lerpf(idle_fov_offset, zoom_out_fov, zoom_t)
	fov = lerpf(fov, target_fov, 1.0 - exp(-zoom_smoothing * delta))

	var dist_mult := lerpf(idle_zoom_distance, 1.0 + zoom_out_distance, speed_ratio)
	var dynamic_offset := _offset * dist_mult
	var desired_look_ahead := Vector3(vel.x, 0.0, vel.z) * look_ahead_time
	desired_look_ahead = desired_look_ahead.limit_length(max_look_ahead)
	_look_ahead = _look_ahead.lerp(desired_look_ahead, 1.0 - exp(-look_ahead_smoothing * delta))
	var desired_pos := _target.global_position + _look_ahead + dynamic_offset
	global_position = global_position.lerp(desired_pos, 1.0 - exp(-follow_smoothing * delta))

	# 2. Acceleration rumble + turning jiggle + impact shake
	var jiggle := Vector3.ZERO
	var rumble := accel_jiggle * clampf(speed_ratio * 0.6 + accel_amount * 0.6, 0.0, 1.0)
	if rumble > 0.0001:
		jiggle.x += sin(_time * 42.0) * rumble
		jiggle.y += cos(_time * 37.0) * rumble * 0.7

	if turn_amount > 0.05 and turn_jiggle > 0.0:
		var t_jig := turn_jiggle * turn_amount * speed_ratio
		jiggle.z += sin(_time * 28.0) * t_jig
		jiggle.x += cos(_time * 23.0) * t_jig * 0.5

	if _shake_strength > 0.001:
		jiggle.x += randf_range(-_shake_strength, _shake_strength) * 0.04
		jiggle.y += randf_range(-_shake_strength, _shake_strength) * 0.04
		jiggle.z += randf_range(-_shake_strength, _shake_strength) * 0.03
		_shake_strength = maxf(0.0, _shake_strength - shake_decay * delta)

	rotation = _base_rotation + jiggle
