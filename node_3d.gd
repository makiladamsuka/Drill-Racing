extends Node3D

@export var world_size: Vector2i = Vector2i(16, 16)
@export var max_height: float = 5.0
@onready var default_chunk: CSGBox3D = $CSGBox3D
@onready var chunk_size: Vector3 = $CSGBox3D.size

func _ready() -> void:
	# FastNoiseLite creates smooth, natural terrain height instead of jagged random spikes
	var noise = FastNoiseLite.new()
	noise.seed = randi()
	noise.frequency = 0.08
	
	for x in range(world_size.x):
		for z in range(world_size.y):
			var new_chunk = default_chunk.duplicate()
			
			
			# Place on X and Z (ground plane), using height_offset for Y
			new_chunk.position = Vector3(x * chunk_size.x, 0, z * chunk_size.z)
			add_child(new_chunk)
			
	default_chunk.queue_free()
