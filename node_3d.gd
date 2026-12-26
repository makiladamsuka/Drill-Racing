extends Node3D

const SUPERBLOCK_SIZE := 6

# Six 5x5 interior road templates (coords 1..5 inside each 6x6 highway superblock).
# Every road cell is guaranteed degree >= 2 when connected to the surrounding highway frame
# (lx == 0, lx == 6, ly == 0, ly == 6), producing seamless L-corners, T-junctions,
# S-curves, downtown loops, and back-alleys with zero dead-ends.
const TEMPLATES := [
	# 0: Double L-Bend Boulevard (two sweeping 90-degree drift corners)
	[
		Vector2i(2, 1), Vector2i(2, 2), Vector2i(3, 2), Vector2i(4, 2), Vector2i(5, 2),
		Vector2i(1, 4), Vector2i(2, 4), Vector2i(3, 4), Vector2i(3, 5),
	],
	# 1: T-Junction Commercial District (cross-street with staggered north/south branches)
	[
		Vector2i(1, 3), Vector2i(2, 3), Vector2i(3, 3), Vector2i(4, 3), Vector2i(5, 3),
		Vector2i(3, 1), Vector2i(3, 2),
		Vector2i(4, 4), Vector2i(4, 5),
	],
	# 2: S-Curve Drift Chicane + Side T-Junction
	[
		Vector2i(2, 1), Vector2i(2, 2), Vector2i(3, 2), Vector2i(4, 2),
		Vector2i(4, 3), Vector2i(4, 4), Vector2i(4, 5),
		Vector2i(1, 4), Vector2i(2, 4), Vector2i(3, 4),
	],
	# 3: Downtown Ring Loop (4 rounded L-corners around a central Mall plaza)
	[
		Vector2i(3, 1),
		Vector2i(2, 2), Vector2i(3, 2), Vector2i(4, 2),
		Vector2i(2, 3),                 Vector2i(4, 3),
		Vector2i(2, 4), Vector2i(3, 4), Vector2i(4, 4),
		Vector2i(3, 5),
	],
	# 4: Cyber Alley Shortcut + Side L-Corner
	[
		Vector2i(2, 1), Vector2i(2, 2), Vector2i(2, 3), Vector2i(2, 4), Vector2i(2, 5),
		Vector2i(3, 3), Vector2i(4, 3), Vector2i(4, 4), Vector2i(4, 5),
	],
	# 5: Four Corner Cuts (4 tight L-bends hugging a dense downtown core)
	[
		Vector2i(1, 2), Vector2i(2, 2), Vector2i(2, 1),
		Vector2i(4, 1), Vector2i(4, 2), Vector2i(5, 2),
		Vector2i(1, 4), Vector2i(2, 4), Vector2i(2, 5),
		Vector2i(4, 5), Vector2i(4, 4), Vector2i(5, 4),
	],
]

@export_group("City Grid")
@export var chunk_size: float = 30.0
@export var view_radius: int = 3          # 3 -> 7x7 chunks around the car
@export var world_seed: int = 42          # Set to 0 for a new random city each run
@export var target_path: NodePath = NodePath("CharacterBody3D")

@export_group("Road Scenes")
@export var road_straight_scene: PackedScene = preload("res://scenes/chunks/road_straight.tscn")
@export var road_crosswalk_scene: PackedScene = preload("res://scenes/chunks/road_straight_crosswalk.tscn")
@export var road_highway_scene: PackedScene = preload("res://scenes/chunks/road_highway.tscn")
@export var road_alley_scene: PackedScene = preload("res://scenes/chunks/road_alley.tscn")
@export var road_corner_scene: PackedScene = preload("res://scenes/chunks/road_corner.tscn")
@export var road_corner_shop_scene: PackedScene = preload("res://scenes/chunks/road_corner_shop.tscn")
@export var road_t_junction_scene: PackedScene = preload("res://scenes/chunks/road_t_junction.tscn")
@export var road_cross_scene: PackedScene = preload("res://scenes/chunks/road_cross.tscn")

@export_group("Block Scenes")
@export var block_pizza_scene: PackedScene = preload("res://scenes/chunks/block_pizza.tscn")
@export var block_ramen_scene: PackedScene = preload("res://scenes/chunks/block_ramen.tscn")
@export var block_mall_scene: PackedScene = preload("res://scenes/chunks/block_mall.tscn")
@export var block_park_scene: PackedScene = preload("res://scenes/chunks/block_park.tscn")
@export var block_parking_scene: PackedScene = preload("res://scenes/chunks/block_parking.tscn")

var _target: Node3D
var _noise := FastNoiseLite.new()
var _active_chunks: Dictionary = {}       # Vector2i -> Node3D
var _last_cell := Vector2i(999999, 999999)
var _active_seed: int = 42


func _ready() -> void:
	_active_seed = world_seed if world_seed != 0 else randi()
	_noise.seed = _active_seed
	_noise.frequency = 0.14

	if target_path != NodePath():
		_target = get_node_or_null(target_path) as Node3D

	_update_chunks()


func _process(_delta: float) -> void:
	_update_chunks()


func _update_chunks() -> void:
	var center_pos := _target.global_position if _target != null else Vector3.ZERO
	var current_cell := Vector2i(
		floori((center_pos.x + chunk_size * 0.5) / chunk_size),
		floori((center_pos.z + chunk_size * 0.5) / chunk_size)
	)
	if current_cell == _last_cell:
		return
	_last_cell = current_cell

	# 1. Spawn missing chunks in view_radius around the car
	for dx in range(-view_radius, view_radius + 1):
		for dz in range(-view_radius, view_radius + 1):
			var cell := Vector2i(current_cell.x + dx, current_cell.y + dz)
			if not _active_chunks.has(cell):
				_spawn_chunk(cell)

	# 2. Remove far-away chunks
	var to_remove: Array[Vector2i] = []
	for cell in _active_chunks.keys():
		if abs(cell.x - current_cell.x) > view_radius or abs(cell.y - current_cell.y) > view_radius:
			to_remove.append(cell)

	for cell in to_remove:
		var old_chunk: Node3D = _active_chunks[cell]
		if is_instance_valid(old_chunk):
			old_chunk.queue_free()
		_active_chunks.erase(cell)


# Returns deterministic superblock template index and symmetry transform for (bx, by)
func _get_superblock_info(bx: int, by: int) -> Dictionary:
	var h := hash(Vector3i(bx, by, _active_seed + 7919))
	var template_idx := posmod(h, TEMPLATES.size())
	var sym := posmod(h >> 4, 8)
	return {
		"template": template_idx,
		"flip_x": (sym & 1) != 0,
		"flip_y": (sym & 2) != 0,
		"swap_xy": (sym & 4) != 0,
	}


# Maps local superblock coords (1..5, 1..5) into canonical template space
func _to_template_local(lx: int, ly: int, info: Dictionary) -> Vector2i:
	var tx := 6 - lx if info["flip_x"] else lx
	var ty := 6 - ly if info["flip_y"] else ly
	if info["swap_xy"]:
		var tmp := tx
		tx = ty
		ty = tmp
	return Vector2i(tx, ty)


func _is_highway_cell(cell: Vector2i) -> bool:
	return posmod(cell.x, SUPERBLOCK_SIZE) == 0 or posmod(cell.y, SUPERBLOCK_SIZE) == 0


func _is_road_cell(cell: Vector2i) -> bool:
	var lx := posmod(cell.x, SUPERBLOCK_SIZE)
	var ly := posmod(cell.y, SUPERBLOCK_SIZE)
	if lx == 0 or ly == 0:
		return true

	var bx := floori(float(cell.x) / float(SUPERBLOCK_SIZE))
	var by := floori(float(cell.y) / float(SUPERBLOCK_SIZE))
	var info := _get_superblock_info(bx, by)
	var local := _to_template_local(lx, ly, info)
	return TEMPLATES[info["template"]].has(local)


func _is_alley_cell(cell: Vector2i) -> bool:
	var lx := posmod(cell.x, SUPERBLOCK_SIZE)
	var ly := posmod(cell.y, SUPERBLOCK_SIZE)
	if lx == 0 or ly == 0:
		return false

	var bx := floori(float(cell.x) / float(SUPERBLOCK_SIZE))
	var by := floori(float(cell.y) / float(SUPERBLOCK_SIZE))
	var info := _get_superblock_info(bx, by)
	if info["template"] != 4:
		return false
	var local := _to_template_local(lx, ly, info)
	return local.x == 2


func _is_ring_center_cell(cell: Vector2i) -> bool:
	var lx := posmod(cell.x, SUPERBLOCK_SIZE)
	var ly := posmod(cell.y, SUPERBLOCK_SIZE)
	if lx != 3 or ly != 3:
		return false
	var bx := floori(float(cell.x) / float(SUPERBLOCK_SIZE))
	var by := floori(float(cell.y) / float(SUPERBLOCK_SIZE))
	var info := _get_superblock_info(bx, by)
	return info["template"] == 3


func _spawn_chunk(cell: Vector2i) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(Vector3i(cell.x, cell.y, _active_seed))

	var scene: PackedScene
	var rot_y := 0.0

	if _is_road_cell(cell):
		# 4-neighbor road autotiling (N = -Z, E = +X, S = +Z, W = -X)
		var n := _is_road_cell(Vector2i(cell.x, cell.y - 1))
		var e := _is_road_cell(Vector2i(cell.x + 1, cell.y))
		var s := _is_road_cell(Vector2i(cell.x, cell.y + 1))
		var w := _is_road_cell(Vector2i(cell.x - 1, cell.y))
		var count := int(n) + int(e) + int(s) + int(w)

		if count == 4:
			scene = road_cross_scene
			rot_y = 0.0
		elif count == 3:
			# Base road_t_junction.png connects N + E + S (missing W)
			scene = road_t_junction_scene
			if not w:
				rot_y = 0.0
			elif not s:
				rot_y = PI * 0.5
			elif not e:
				rot_y = PI
			else: # not n
				rot_y = -PI * 0.5
		elif count == 2:
			if n and s:
				scene = _pick_straight_road(cell, rng)
				rot_y = 0.0
			elif e and w:
				scene = _pick_straight_road(cell, rng)
				rot_y = PI * 0.5
			else:
				# Rounded L-corner (base road_corner.png connects N + E)
				# 65% chance to spawn a neon shop tucked right into the corner sidewalk!
				scene = road_corner_shop_scene if rng.randf() < 0.65 else road_corner_scene
				if n and e:
					rot_y = 0.0
				elif n and w:
					rot_y = PI * 0.5
				elif s and w:
					rot_y = PI
				else: # s and e
					rot_y = -PI * 0.5
		else:
			# Fallback (never reached with our guaranteed-connected templates)
			scene = road_straight_scene
			rot_y = 0.0 if (n or s) else PI * 0.5
	else:
		# Non-road city block: context-aware buildings & landmarks
		if _is_ring_center_cell(cell):
			# Center of a Downtown Ring Loop always gets a landmark Central Mall!
			scene = block_mall_scene
		else:
			var adj_roads := (
				int(_is_road_cell(Vector2i(cell.x, cell.y - 1)))
				+ int(_is_road_cell(Vector2i(cell.x + 1, cell.y)))
				+ int(_is_road_cell(Vector2i(cell.x, cell.y + 1)))
				+ int(_is_road_cell(Vector2i(cell.x - 1, cell.y)))
			)
			var district := _noise.get_noise_2d(float(cell.x), float(cell.y))
			var roll := rng.randf()

			if adj_roads >= 2:
				# Corner / junction-facing block: prime commercial shops & malls!
				if district > 0.20 and roll < 0.30:
					scene = block_mall_scene
				elif roll < 0.55:
					scene = block_pizza_scene
				else:
					scene = block_ramen_scene
			elif district > 0.24:
				# Dense downtown district
				if roll < 0.28:
					scene = block_mall_scene
				elif roll < 0.64:
					scene = block_pizza_scene
				else:
					scene = block_ramen_scene
			elif district < -0.28:
				# Cyber park pocket
				scene = block_park_scene if roll < 0.85 else block_parking_scene
			else:
				# Tightly packed neon commercial district
				if roll < 0.46:
					scene = block_pizza_scene
				elif roll < 0.92:
					scene = block_ramen_scene
				else:
					scene = block_parking_scene

		rot_y = float(rng.randi_range(0, 3)) * (PI * 0.5)

	if scene == null:
		return

	var chunk := scene.instantiate() as Node3D
	chunk.position = Vector3(cell.x * chunk_size, 0.0, cell.y * chunk_size)
	chunk.rotation.y = rot_y
	add_child(chunk)
	_active_chunks[cell] = chunk


func _pick_straight_road(cell: Vector2i, rng: RandomNumberGenerator) -> PackedScene:
	if _is_highway_cell(cell):
		return road_highway_scene
	if _is_alley_cell(cell):
		return road_alley_scene
	return road_crosswalk_scene if rng.randf() < 0.25 else road_straight_scene
