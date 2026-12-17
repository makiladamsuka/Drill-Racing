@tool
extends Sprite3D

@export var show_sprites: bool = false:
	set(value):
		show_sprites = value
		if not is_inside_tree():
			return
		if show_sprites:
			render_sprites()
		else:
			clear_sprites()

@export var rotate_sprites: bool = false
@export var slice_offset: float = 0.05:
	set(value):
		slice_offset = value
		if is_inside_tree() and (show_sprites or not Engine.is_editor_hint()):
			render_sprites()


func _ready() -> void:
	axis = Vector3.AXIS_Y
	texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
	frame = 0
	if not Engine.is_editor_hint() or show_sprites:
		render_sprites()


func _process(delta: float) -> void:
	if rotate_sprites and Engine.is_editor_hint():
		for child in get_children():
			if child is Sprite3D:
				child.rotation.y += delta


func clear_sprites() -> void:
	for child in get_children():
		remove_child(child)
		child.queue_free()


func render_sprites() -> void:
	clear_sprites()
	if texture == null or hframes <= 0:
		return
	axis = Vector3.AXIS_Y
	texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
	frame = 0
	for i in range(1, hframes):
		var next_sprite := Sprite3D.new()
		next_sprite.texture = texture
		next_sprite.hframes = hframes
		next_sprite.frame = i
		next_sprite.axis = Vector3.AXIS_Y
		next_sprite.pixel_size = pixel_size
		next_sprite.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
		next_sprite.position = Vector3(0.0, i * slice_offset, 0.0)
		add_child(next_sprite)
