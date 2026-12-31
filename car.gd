extends CharacterBody3D

@export_group("Engine & Braking")
@export var acceleration: float = 42.0
@export var brake_force: float = 75.0
@export var max_speed: float = 28.0
@export var max_reverse_speed: float = 10.0
@export var friction: float = 14.0
@export var air_drag: float = 0.35
@export var gravity: float = 24.0

@export_group("Front-Wheel Steering")
@export var wheelbase: float = 3.0                # Distance between front and rear axles
@export var max_steer_angle: float = 28.0         # Max front wheel angle in degrees
@export var high_speed_steer_scale: float = 0.42  # Tighter steering angle at top speed
@export var steer_response: float = 12.0          # How fast the front wheels turn

@export_group("Tire Grip & Drift")
@export var lateral_grip: float = 45.0            # High bite = zero ice-sliding in normal turns
@export var drift_grip: float = 2.6               # Smooth controllable slide when holding Spacebar
@export var drift_steer_boost: float = 1.65       # Extra front-steer authority when drifting
@export var drift_oversteer_kick: float = 1.8     # Rear tail kick-out rate when drifting (rad/s)
@export var drift_brake_drag: float = 4.0         # Gentle handbrake speed bleed while drifting

@export_group("Suspension Feel")
@export var body_roll_amount: float = 0.08        # Outward lean in corners (radians)
@export var body_pitch_amount: float = 0.05       # Squat on launch / nose-dive on brake
@export var drift_smoke_threshold: float = 2.0    # Lateral slip speed that triggers tyre smoke
@export var fast_smoke_speed: float = 20.0        # Forward speed that also triggers tyre smoke

var _steer_angle: float = 0.0
var _prev_forward_speed: float = 0.0

@onready var _visual: Node3D = get_node_or_null("VisualPivot") as Node3D
@onready var _left_smoke: GPUParticles3D = get_node_or_null("LeftRearSmoke") as GPUParticles3D
@onready var _right_smoke: GPUParticles3D = get_node_or_null("RightRearSmoke") as GPUParticles3D
@onready var _taillight: OmniLight3D = get_node_or_null("VisualPivot/TaillightGlow") as OmniLight3D


func _physics_process(delta: float) -> void:
	# Support both Arrow keys (ui_*) and WASD
	var turn_input := Input.get_axis("ui_left", "ui_right")
	if turn_input == 0.0:
		turn_input = float(Input.is_key_pressed(KEY_D)) - float(Input.is_key_pressed(KEY_A))

	var throttle_input := Input.get_axis("ui_down", "ui_up")
	if throttle_input == 0.0:
		throttle_input = float(Input.is_key_pressed(KEY_W)) - float(Input.is_key_pressed(KEY_S))

	# Preserve vertical velocity for real gravity
	var vel_y := velocity.y
	if not is_on_floor():
		vel_y -= gravity * delta
	else:
		vel_y = maxf(vel_y, -0.5)

	# In Godot 3D: -Z is forward, +X is right, +Y is up
	var forward := -transform.basis.z
	var right := transform.basis.x
	var forward_speed := velocity.dot(forward)
	var handbrake := Input.is_key_pressed(KEY_SPACE)
	var is_drifting := handbrake and is_on_floor() and absf(forward_speed) > 2.5

	# 1. Smoothly turn the front wheels (unlocked extra angle while drifting)
	var speed_ratio := clampf(absf(forward_speed) / maxf(max_speed, 0.1), 0.0, 1.0)
	var speed_steer_scale := lerpf(1.0, high_speed_steer_scale, speed_ratio)
	if is_drifting:
		speed_steer_scale = minf(1.2, speed_steer_scale * drift_steer_boost)
	var target_steer := -turn_input * deg_to_rad(max_steer_angle) * speed_steer_scale
	_steer_angle = lerpf(_steer_angle, target_steer, 1.0 - exp(-steer_response * delta))

	# 2. Accelerate, brake, or coast (only when tires are on the ground)
	if is_on_floor():
		if throttle_input != 0.0:
			var is_braking := (forward_speed * throttle_input) < -0.5
			var force := brake_force if is_braking else acceleration
			# Slight power-through boost when holding throttle during a drift
			if is_drifting and not is_braking:
				force *= 0.85
			velocity += forward * throttle_input * force * delta
		else:
			velocity = velocity.move_toward(Vector3.ZERO, friction * delta)

		if is_drifting:
			velocity = velocity.move_toward(Vector3.ZERO, drift_brake_drag * delta)

	velocity *= maxf(0.0, 1.0 - air_drag * delta)
	forward_speed = clampf(velocity.dot(forward), -max_reverse_speed, max_speed)

	# 3. Bicycle-model front-wheel steering + rear oversteer kick when drifting
	if is_on_floor() and absf(forward_speed) > 0.1:
		var rear_wheel := global_position - forward * (wheelbase * 0.5)
		var front_wheel := global_position + forward * (wheelbase * 0.5)
		rear_wheel += forward * forward_speed * delta
		front_wheel += forward.rotated(Vector3.UP, _steer_angle) * forward_speed * delta

		var new_heading := (front_wheel - rear_wheel).normalized()
		if new_heading.length_squared() > 0.0001:
			rotation.y = atan2(-new_heading.x, -new_heading.z)

		# Extra rear swing when handbrake-drifting so you can whip around tight corners
		if is_drifting and turn_input != 0.0:
			var reverse_sign := 1.0 if forward_speed >= 0.0 else -1.0
			rotate_y(-turn_input * drift_oversteer_kick * reverse_sign * delta)

		forward = -transform.basis.z
		right = transform.basis.x

	# 4. High-bite lateral grip (Spacebar drops to smooth drift_grip)
	var forward_vel := forward * clampf(velocity.dot(forward), -max_reverse_speed, max_speed)
	var lateral_vel := right * velocity.dot(right)
	if is_on_floor():
		var grip := drift_grip if handbrake else lateral_grip
		lateral_vel = lateral_vel.lerp(Vector3.ZERO, 1.0 - exp(-grip * delta))

	velocity = forward_vel + lateral_vel
	velocity.y = vel_y
	move_and_slide()

	# 5. Subtle visual suspension pitch & body roll on Sprite3D (extra lean during drift)
	if _visual != null:
		var accel_g := clampf((forward_speed - _prev_forward_speed) / maxf(delta * 35.0, 0.001), -1.0, 1.0)
		var lateral_g := clampf(lateral_vel.dot(right) / 8.0 + turn_input * speed_ratio * 0.6, -1.0, 1.0)
		var roll_mult := 1.45 if is_drifting else 1.0
		var target_pitch := accel_g * body_pitch_amount
		var target_roll := -lateral_g * body_roll_amount * roll_mult
		_visual.rotation.x = lerpf(_visual.rotation.x, target_pitch, 1.0 - exp(-10.0 * delta))
		_visual.rotation.z = lerpf(_visual.rotation.z, target_roll, 1.0 - exp(-10.0 * delta))
	_prev_forward_speed = forward_speed

	# 6. Rear tyre smoke: thick cloud when drifting, lighter trail at high speed
	var lateral_speed := absf(lateral_vel.dot(right))
	var active_drift := is_on_floor() and absf(forward_speed) > 2.5 and (
		lateral_speed > drift_smoke_threshold or handbrake
	)
	var high_speed := is_on_floor() and absf(forward_speed) >= fast_smoke_speed
	var show_smoke := active_drift or high_speed
	var smoke_density := 1.0 if active_drift else 0.25
	if _left_smoke != null:
		_left_smoke.emitting = show_smoke
		_left_smoke.amount_ratio = smoke_density
	if _right_smoke != null:
		_right_smoke.emitting = show_smoke
		_right_smoke.amount_ratio = smoke_density

	# 7. Dynamic brake / drift taillight flare
	if _taillight != null:
		var braking_now := (forward_speed * throttle_input) < -0.5 or handbrake
		var target_tail := 5.5 if braking_now else 2.0
		_taillight.light_energy = lerpf(_taillight.light_energy, target_tail, 1.0 - exp(-12.0 * delta))
