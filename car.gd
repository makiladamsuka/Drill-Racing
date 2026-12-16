extends CharacterBody2D

@export var speed: float = 500.0
@export var rotation_speed: float = 3.5


func _physics_process(delta: float) -> void:
	# Support both Arrow keys (ui_*) and WASD
	var turn_direction := Input.get_axis("ui_left", "ui_right")
	if turn_direction == 0.0:
		turn_direction = float(Input.is_key_pressed(KEY_D)) - float(Input.is_key_pressed(KEY_A))

	var move_direction := Input.get_axis("ui_down", "ui_up")
	if move_direction == 0.0:
		move_direction = float(Input.is_key_pressed(KEY_W)) - float(Input.is_key_pressed(KEY_S))

	if move_direction != 0.0:
		rotation += turn_direction * rotation_speed * delta

	# Car slices face Up (-Y), so forward is -transform.y
	velocity = -transform.y * move_direction * speed

	move_and_slide()
