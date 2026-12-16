@tool
extends Sprite2D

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


func _ready() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	if not Engine.is_editor_hint() or show_sprites:
		render_sprites()


func _process(delta: float) -> void:
	if rotate_sprites and Engine.is_editor_hint():
		for child in get_children():
			if child is Sprite2D:
				child.rotation += delta
	elif get_parent() is Node2D:
		# Keep stack offset pointing straight up the screen while slices match parent heading
		var parent_rot := (get_parent() as Node2D).global_rotation
		global_rotation = 0.0
		for child in get_children():
			if child is Sprite2D:
				child.rotation = parent_rot


func clear_sprites() -> void:
	for child in get_children():
		remove_child(child)
		child.queue_free()


func render_sprites() -> void:
	clear_sprites()
	if texture == null or hframes <= 0:
		return
	self_modulate.a = 0.0  # Hides parent texture without hiding children
	for i in range(hframes):
		var next_sprite := Sprite2D.new()
		next_sprite.texture = texture
		next_sprite.hframes = hframes
		next_sprite.frame = i
		next_sprite.position = Vector2(0, -i)
		next_sprite.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		add_child(next_sprite)
