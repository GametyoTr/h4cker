extends Node3D

const CITY_BLOCKS := [-48.0, -16.0, 16.0, 48.0]
const MISSION_NAMES := [
	"Sahil Teslimatı",
	"Çarşıya Uğra",
	"Galata Manzarası",
]
const MISSION_TARGETS := [
	Vector3(43.0, 0.0, -43.0),
	Vector3(-43.0, 0.0, 43.0),
	Vector3(48.0, 0.0, -16.0),
]
const PAINTS := [
	Color("#dc7455"),
	Color("#e2ba64"),
	Color("#397f89"),
	Color("#d8d1bd"),
]
const CHARACTER_COLORS := [
	Color("#b85f48"),
	Color("#397f89"),
	Color("#c19a55"),
]

var screen_mode := "menu"
var active_screen := "main"
var player: CharacterBody3D
var vehicle: CharacterBody3D
var camera: Camera3D
var objective_marker: Node3D
var preview_character: Node3D
var ui_layer: CanvasLayer
var ui_root: Control
var hud_mission: Label
var hud_status: Label
var hud_speed: Label
var toast_label: Label
var joystick_base: Control
var joystick_knob: Control
var mobile_axis := Vector2.ZERO
var traffic: Array[Dictionary] = []
var mission_index := 0
var credits := 0
var selected_character := 0
var selected_paint := 0
var driving := false
var mission_complete := false
var dash_cooldown := 0.0
var elapsed_game_time := 0.0
var toast_time := 0.0
var menu_time := 0.0
var menu_camera_origin := Vector3.ZERO
var joystick_sensitivity := 1.0
var reduced_motion := false


func _ready() -> void:
	_setup_environment()
	_build_city()
	_build_player()
	_build_vehicle()
	_build_traffic()
	_build_objective()
	_build_ui()
	_show_main_menu()


func _physics_process(delta: float) -> void:
	_tick_traffic(delta)
	if screen_mode == "menu":
		menu_time += delta
		if not reduced_motion and camera:
			camera.global_position = menu_camera_origin + Vector3(sin(menu_time * 0.16) * 0.45, sin(menu_time * 0.11) * 0.18, 0.0)
			camera.look_at(Vector3(0.0, 4.0, 0.0), Vector3.UP)
	if toast_time > 0.0:
		toast_time -= delta
		if toast_time <= 0.0 and toast_label:
			toast_label.visible = false
	if dash_cooldown > 0.0:
		dash_cooldown -= delta
	if screen_mode != "playing":
		return
	elapsed_game_time += delta
	if driving:
		_drive_vehicle(delta)
	else:
		_move_player(delta)
	_update_camera()
	_update_hud()


func _input(event: InputEvent) -> void:
	if screen_mode == "playing" and event.is_action_pressed("ui_cancel"):
		_toggle_pause()
	elif screen_mode == "pause" and event.is_action_pressed("ui_cancel"):
		_resume_game()


func _setup_environment() -> void:
	var world := WorldEnvironment.new()
	var environment := Environment.new()
	environment.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	var sky_material := ProceduralSkyMaterial.new()
	sky_material.sky_top_color = Color("#152b42")
	sky_material.sky_horizon_color = Color("#e8a071")
	sky_material.ground_bottom_color = Color("#242d36")
	sky_material.ground_horizon_color = Color("#d98a62")
	sky_material.sun_angle_max = 18.0
	sky_material.use_debanding = true
	sky.sky_material = sky_material
	environment.sky = sky
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color("#8794a2")
	environment.ambient_light_energy = 0.55
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	world.environment = environment
	add_child(world)

	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-38.0, -28.0, 0.0)
	sun.light_color = Color("#ffd2a1")
	sun.light_energy = 1.35
	sun.shadow_enabled = true
	add_child(sun)


func _build_city() -> void:
	_make_box(self, "CityGround", Vector3(180.0, 0.4, 180.0), Vector3(0.0, -0.3, 0.0), Color("#66716d"), true)
	_make_box(self, "Waterfront", Vector3(180.0, 0.1, 20.0), Vector3(0.0, -0.04, -82.0), Color("#355564"), false)

	for road_axis in CITY_BLOCKS:
		_make_box(self, "RoadX", Vector3(12.0, 0.08, 180.0), Vector3(road_axis, -0.05, 0.0), Color("#303338"), false)
		_make_box(self, "RoadZ", Vector3(180.0, 0.08, 12.0), Vector3(0.0, -0.045, road_axis), Color("#303338"), false)
		_add_road_markings(road_axis)

	var rng := RandomNumberGenerator.new()
	rng.seed = 24122026
	for block_x in range(CITY_BLOCKS.size() - 1):
		for block_z in range(CITY_BLOCKS.size() - 1):
			var center_x: float = (CITY_BLOCKS[block_x] + CITY_BLOCKS[block_x + 1]) * 0.5
			var center_z: float = (CITY_BLOCKS[block_z] + CITY_BLOCKS[block_z + 1]) * 0.5
			for building_index in range(3):
				var x := center_x + rng.randf_range(-6.0, 6.0)
				var z := center_z + rng.randf_range(-6.0, 6.0)
				var width := rng.randf_range(8.0, 13.0)
				var depth := rng.randf_range(8.0, 13.0)
				var height := rng.randf_range(9.0, 27.0)
				var facades: Array[Color] = [
					Color("#a9896e"),
					Color("#c2a887"),
					Color("#958d7c"),
					Color("#bb9479"),
					Color("#7d8886"),
				]
				var facade: Color = facades[rng.randi_range(0, 4)]
				_make_building(x, z, width, depth, height, facade, rng)

	_add_landmark(Vector3(-54.0, 0.0, -54.0), "Tarihi Kubbe", Color("#b99873"))
	_add_galata_tower(Vector3(61.0, 0.0, -47.0))

	for lamp_x in CITY_BLOCKS:
		for lamp_z in CITY_BLOCKS:
			_add_street_lamp(Vector3(lamp_x + 8.0, 0.0, lamp_z + 8.0))


func _add_road_markings(axis_position: float) -> void:
	for mark in range(-8, 9):
		var line_position := float(mark) * 10.0
		_make_box(self, "LaneDash", Vector3(0.18, 0.025, 3.2), Vector3(axis_position, 0.012, line_position), Color("#d9c99e"), false)
		_make_box(self, "LaneDash", Vector3(3.2, 0.025, 0.18), Vector3(line_position, 0.013, axis_position), Color("#d9c99e"), false)


func _make_building(x: float, z: float, width: float, depth: float, height: float, facade: Color, rng: RandomNumberGenerator) -> void:
	var building := StaticBody3D.new()
	building.name = "Building"
	building.position = Vector3(x, height * 0.5, z)
	var mesh_instance := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(width, height, depth)
	mesh_instance.mesh = box
	var material := StandardMaterial3D.new()
	material.albedo_color = facade
	material.roughness = 0.9
	mesh_instance.material_override = material
	building.add_child(mesh_instance)
	var collider := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = box.size
	collider.shape = shape
	building.add_child(collider)
	add_child(building)

	var window_color := Color("#f6c982")
	for floor_index in range(1, int(height / 4.0)):
		for side in [-1.0, 1.0]:
			var window := MeshInstance3D.new()
			var window_mesh := BoxMesh.new()
			window_mesh.size = Vector3(0.8, 1.0, 0.08)
			window.mesh = window_mesh
			var window_material := StandardMaterial3D.new()
			window_material.albedo_color = window_color.darkened(rng.randf_range(0.0, 0.55))
			window_material.emission_enabled = true
			window_material.emission = window_material.albedo_color
			window_material.emission_energy_multiplier = 0.25
			window.material_override = window_material
			window.position = Vector3(
				x + side * width * 0.25,
				floor_index * 3.4 - height * 0.5 + 1.4,
				z - depth * 0.5 - 0.06
			)
			add_child(window)


func _add_landmark(position: Vector3, landmark_name: String, color: Color) -> void:
	var base := _make_box(self, landmark_name, Vector3(8.0, 5.0, 8.0), position + Vector3(0.0, 2.5, 0.0), color, true)
	base.name = landmark_name
	for index in range(4):
		var dome := MeshInstance3D.new()
		var dome_mesh := SphereMesh.new()
		dome_mesh.radius = 2.4 - index * 0.3
		dome_mesh.height = 2.2 - index * 0.25
		dome.mesh = dome_mesh
		var dome_material := StandardMaterial3D.new()
		dome_material.albedo_color = color.lightened(0.12)
		dome.material_override = dome_material
		dome.position = position + Vector3(0.0, 5.8 + index * 0.45, 0.0)
		add_child(dome)


func _add_galata_tower(position: Vector3) -> void:
	var tower := StaticBody3D.new()
	tower.name = "GalataInspiredTower"
	tower.position = position
	var cylinder := MeshInstance3D.new()
	var cylinder_mesh := CylinderMesh.new()
	cylinder_mesh.top_radius = 2.0
	cylinder_mesh.bottom_radius = 3.0
	cylinder_mesh.height = 19.0
	cylinder.mesh = cylinder_mesh
	var stone := StandardMaterial3D.new()
	stone.albedo_color = Color("#ad8d6a")
	stone.roughness = 0.85
	cylinder.material_override = stone
	cylinder.position.y = 9.5
	tower.add_child(cylinder)
	var collider := CollisionShape3D.new()
	var collider_shape := CylinderShape3D.new()
	collider_shape.radius = 3.0
	collider_shape.height = 19.0
	collider.shape = collider_shape
	collider.position.y = 9.5
	tower.add_child(collider)
	var roof := MeshInstance3D.new()
	var roof_mesh := CylinderMesh.new()
	roof_mesh.top_radius = 0.0
	roof_mesh.bottom_radius = 2.5
	roof_mesh.height = 3.5
	roof.mesh = roof_mesh
	roof.material_override = stone
	roof.position.y = 20.5
	tower.add_child(roof)
	add_child(tower)


func _add_street_lamp(position: Vector3) -> void:
	_make_box(self, "LampPost", Vector3(0.14, 4.2, 0.14), position + Vector3(0.0, 2.1, 0.0), Color("#343c41"), false)
	_make_box(self, "Lamp", Vector3(0.9, 0.25, 0.45), position + Vector3(0.0, 4.25, 0.0), Color("#f2c578"), false)


func _build_player() -> void:
	player = CharacterBody3D.new()
	player.name = "Player"
	player.position = Vector3(-3.0, 0.0, 12.0)
	var collision := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.42
	capsule.height = 1.8
	collision.shape = capsule
	collision.position.y = 0.9
	player.add_child(collision)
	var torso := MeshInstance3D.new()
	torso.name = "Outfit"
	var torso_mesh := CapsuleMesh.new()
	torso_mesh.radius = 0.4
	torso_mesh.height = 1.75
	torso.mesh = torso_mesh
	torso.position.y = 0.88
	torso.material_override = _material(PAINTS[0])
	player.add_child(torso)
	var head := MeshInstance3D.new()
	var head_mesh := SphereMesh.new()
	head_mesh.radius = 0.23
	head_mesh.height = 0.46
	head.mesh = head_mesh
	head.position.y = 1.92
	head.material_override = _material(Color("#c58c69"))
	player.add_child(head)
	add_child(player)

	camera = Camera3D.new()
	camera.name = "FollowCamera"
	camera.current = true
	camera.fov = 68.0
	add_child(camera)


func _build_vehicle() -> void:
	vehicle = CharacterBody3D.new()
	vehicle.name = "SahilSedani"
	vehicle.position = Vector3(1.0, 0.0, 12.0)
	var body_collision := CollisionShape3D.new()
	var body_shape := BoxShape3D.new()
	body_shape.size = Vector3(2.0, 1.0, 4.1)
	body_collision.shape = body_shape
	body_collision.position.y = 0.72
	vehicle.add_child(body_collision)

	var body := MeshInstance3D.new()
	var body_mesh := BoxMesh.new()
	body_mesh.size = Vector3(2.05, 0.72, 4.2)
	body.mesh = body_mesh
	body.name = "Paint"
	body.position.y = 0.68
	body.material_override = _material(PAINTS[selected_paint])
	vehicle.add_child(body)

	var cabin := MeshInstance3D.new()
	var cabin_mesh := BoxMesh.new()
	cabin_mesh.size = Vector3(1.55, 0.68, 2.0)
	cabin.mesh = cabin_mesh
	cabin.position = Vector3(0.0, 1.28, -0.18)
	cabin.material_override = _material(Color("#54636a"))
	vehicle.add_child(cabin)

	for side in [-1.0, 1.0]:
		for axle in [-1.35, 1.35]:
			var wheel := MeshInstance3D.new()
			var wheel_mesh := CylinderMesh.new()
			wheel_mesh.top_radius = 0.38
			wheel_mesh.bottom_radius = 0.38
			wheel_mesh.height = 0.24
			wheel.mesh = wheel_mesh
			wheel.rotation.z = PI * 0.5
			wheel.position = Vector3(side * 1.02, 0.38, axle)
			wheel.material_override = _material(Color("#1b2024"))
			vehicle.add_child(wheel)

	_make_box(vehicle, "Headlights", Vector3(1.5, 0.18, 0.08), Vector3(0.0, 0.72, -2.12), Color("#fff1c6"), false)
	add_child(vehicle)


func _build_traffic() -> void:
	var traffic_colors := [Color("#d18b53"), Color("#577c88"), Color("#c9c4b8"), Color("#9a5c4c")]
	for index in range(7):
		var car := Node3D.new()
		car.name = "AmbientTraffic"
		var body := MeshInstance3D.new()
		var mesh := BoxMesh.new()
		mesh.size = Vector3(1.55, 0.62, 3.1)
		body.mesh = mesh
		body.position.y = 0.48
		body.material_override = _material(traffic_colors[index % traffic_colors.size()])
		car.add_child(body)
		car.position = Vector3(-82.0 + index * 23.0, 0.0, -6.0 if index % 2 == 0 else 6.0)
		add_child(car)
		traffic.append({
			"node": car,
			"speed": 5.0 + float(index % 3),
			"direction": 1.0 if index % 2 == 0 else -1.0,
		})


func _build_objective() -> void:
	objective_marker = Node3D.new()
	objective_marker.name = "MissionMarker"
	var ring := MeshInstance3D.new()
	var ring_mesh := CylinderMesh.new()
	ring_mesh.top_radius = 2.0
	ring_mesh.bottom_radius = 2.0
	ring_mesh.height = 0.12
	ring.mesh = ring_mesh
	ring.position.y = 0.08
	ring.material_override = _material(Color("#e77b55"), true)
	objective_marker.add_child(ring)
	var beam := MeshInstance3D.new()
	var beam_mesh := CylinderMesh.new()
	beam_mesh.top_radius = 0.18
	beam_mesh.bottom_radius = 0.18
	beam_mesh.height = 3.2
	beam.mesh = beam_mesh
	beam.position.y = 1.7
	beam.material_override = _material(Color("#eab75b"), true)
	objective_marker.add_child(beam)
	add_child(objective_marker)
	_place_objective()


func _place_objective() -> void:
	if objective_marker:
		objective_marker.position = MISSION_TARGETS[mission_index % MISSION_TARGETS.size()]


func _make_box(parent: Node, node_name: String, size: Vector3, position: Vector3, color: Color, collision: bool) -> Node3D:
	var instance: Node3D
	if collision:
		instance = StaticBody3D.new()
	else:
		instance = MeshInstance3D.new()
	instance.name = node_name
	instance.position = position
	var mesh_instance: MeshInstance3D
	if instance is MeshInstance3D:
		mesh_instance = instance
	else:
		mesh_instance = MeshInstance3D.new()
		instance.add_child(mesh_instance)
	var mesh := BoxMesh.new()
	mesh.size = size
	mesh_instance.mesh = mesh
	mesh_instance.material_override = _material(color)
	if collision:
		var shape := CollisionShape3D.new()
		var box_shape := BoxShape3D.new()
		box_shape.size = size
		shape.shape = box_shape
		instance.add_child(shape)
	parent.add_child(instance)
	return instance


func _material(color: Color, emissive: bool = false) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.roughness = 0.78
	if emissive:
		material.emission_enabled = true
		material.emission = color
		material.emission_energy_multiplier = 0.8
	return material


func _tick_traffic(delta: float) -> void:
	for entry in traffic:
		var car: Node3D = entry["node"]
		car.position.x += float(entry["speed"]) * float(entry["direction"]) * delta
		if car.position.x > 88.0:
			car.position.x = -88.0
		elif car.position.x < -88.0:
			car.position.x = 88.0


func _move_player(delta: float) -> void:
	var axis := _get_control_axis()
	var direction := Vector3(axis.x, 0.0, -axis.y)
	if direction.length_squared() > 1.0:
		direction = direction.normalized()
	player.velocity.x = direction.x * 6.0
	player.velocity.z = direction.z * 6.0
	if not player.is_on_floor():
		player.velocity.y -= 20.0 * delta
	else:
		player.velocity.y = 0.0
	if direction.length_squared() > 0.01:
		player.rotation.y = atan2(-direction.x, -direction.z)
	player.move_and_slide()


func _drive_vehicle(delta: float) -> void:
	var axis := _get_control_axis()
	vehicle.rotation.y -= axis.x * delta * (0.9 + absf(axis.y) * 0.65)
	var forward := -vehicle.global_transform.basis.z
	var target_speed := axis.y * 17.0
	var current_speed := Vector2(vehicle.velocity.x, vehicle.velocity.z).length()
	if absf(axis.y) < 0.05:
		target_speed = move_toward(current_speed, 0.0, 5.0 * delta)
		if current_speed > 0.1:
			target_speed *= signf(vehicle.velocity.dot(forward))
	vehicle.velocity.x = move_toward(vehicle.velocity.x, forward.x * target_speed, 14.0 * delta)
	vehicle.velocity.z = move_toward(vehicle.velocity.z, forward.z * target_speed, 14.0 * delta)
	vehicle.velocity.y = 0.0
	vehicle.move_and_slide()


func _get_control_axis() -> Vector2:
	if mobile_axis.length() > 0.08:
		return mobile_axis * joystick_sensitivity
	return Vector2(
		float(Input.is_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT)) - float(Input.is_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT)),
		float(Input.is_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP)) - float(Input.is_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN))
	).limit_length(1.0)


func _update_camera() -> void:
	var target_node: Node3D = vehicle if driving else player
	var target := target_node.global_position + Vector3(0.0, 1.3, 0.0)
	var backward := target_node.global_transform.basis.z.normalized()
	var desired := target + backward * (10.0 if driving else 7.5) + Vector3(0.0, 4.0 if driving else 3.0, 0.0)
	camera.global_position = camera.global_position.lerp(desired, 0.12 if not reduced_motion else 0.35)
	camera.look_at(target, Vector3.UP)


func _update_hud() -> void:
	if not hud_mission:
		return
	var target_node: Node3D = vehicle if driving else player
	var distance := target_node.global_position.distance_to(MISSION_TARGETS[mission_index % MISSION_TARGETS.size()])
	hud_mission.text = "GÖREV  %s  •  %.0f m" % [MISSION_NAMES[mission_index % MISSION_NAMES.size()], distance]
	hud_status.text = "₺ %d   •   %s" % [credits, "ARAÇTA" if driving else "YAYA"]
	hud_speed.text = "%03d km/sa" % int(Vector2(vehicle.velocity.x, vehicle.velocity.z).length() * 3.6) if driving else "YÜRÜYÜŞ"


func _build_ui() -> void:
	ui_layer = CanvasLayer.new()
	ui_layer.layer = 10
	add_child(ui_layer)
	ui_root = Control.new()
	ui_root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	ui_layer.add_child(ui_root)


func _reset_ui() -> void:
	if ui_root:
		for child in ui_root.get_children():
			child.queue_free()
		hud_mission = null
		hud_status = null
		hud_speed = null
		toast_label = null
		joystick_base = null
		joystick_knob = null


func _show_main_menu() -> void:
	screen_mode = "menu"
	active_screen = "main"
	_reset_ui()
	var panel := _panel(ui_root, 56.0, 42.0, 460.0, 632.0)
	var stack := _vbox(panel, 30.0)
	_label(stack, "İSTANBUL\nSOKAKLARI", 44, Color("#f1d0a6"))
	_label(stack, "KURGUSAL BİR ŞEHRİN HİKÂYESİ", 16, Color("#e77b55"))
	_label(stack, "Gün batımında kıyı yolları, dar sokaklar ve yeni bir başlangıç.", 17, Color("#d6dce1"))
	_spacer(stack, 12.0)
	_menu_button(stack, "YENİ OYUN", _show_character_select, true)
	var continue_button := _menu_button(stack, "DEVAM ET", _continue_game)
	continue_button.disabled = not FileAccess.file_exists("user://save.json")
	_menu_button(stack, "ÇOK OYUNCULU", _show_multiplayer)
	_menu_button(stack, "GARAJ", _show_garage)
	_menu_button(stack, "AYARLAR", _show_settings)
	_menu_button(stack, "ÇIKIŞ", _exit_game)
	_label(stack, "ÖZGÜN BİR MOBİL AÇIK DÜNYA PROTOTİPİ", 12, Color("#9ca8af"))
	_set_menu_camera()


func _show_character_select() -> void:
	active_screen = "character"
	_reset_ui()
	var panel := _panel(ui_root, 64.0, 70.0, 520.0, 580.0)
	var stack := _vbox(panel, 22.0)
	_label(stack, "KARAKTERİNİ SEÇ", 32, Color("#f1d0a6"))
	_label(stack, "Şehirde kendi yolunu çiz.", 18, Color("#d6dce1"))
	for index in range(3):
		var names := ["Deniz • fotoğrafçı", "Ece • mekanik ustası", "Mert • kurye"]
		var button := _menu_button(stack, names[index], _select_character.bind(index))
		button.button_pressed = selected_character == index
	_menu_button(stack, "ŞEHRE GİR", _start_new_game, true)
	_menu_button(stack, "GERİ", _show_main_menu)


func _select_character(index: int) -> void:
	selected_character = index
	var outfit := player.get_node_or_null("Outfit") as MeshInstance3D
	if outfit:
		outfit.material_override = _material(CHARACTER_COLORS[selected_character])
	_show_character_select()


func _show_garage() -> void:
	active_screen = "garage"
	_reset_ui()
	var panel := _panel(ui_root, 64.0, 72.0, 520.0, 572.0)
	var stack := _vbox(panel, 22.0)
	_label(stack, "GARAJ", 34, Color("#f1d0a6"))
	_label(stack, "Kıyı Sedanı • şehir sınıfı", 20, Color("#d6dce1"))
	_label(stack, "Boya seçimi (kozmetik)", 15, Color("#e77b55"))
	for index in range(PAINTS.size()):
		var swatch := Button.new()
		swatch.text = "BOYA %02d%s" % [index + 1, "  ✓" if selected_paint == index else ""]
		swatch.custom_minimum_size = Vector2(280.0, 48.0)
		swatch.size = Vector2(280.0, 48.0)
		swatch.add_theme_color_override("font_color", PAINTS[index])
		swatch.pressed.connect(_select_paint.bind(index))
		stack.add_child(swatch)
	_menu_button(stack, "GERİ", _show_main_menu)


func _select_paint(index: int) -> void:
	selected_paint = index
	var paint_node := vehicle.get_node_or_null("Paint") as MeshInstance3D
	if paint_node:
		paint_node.material_override = _material(PAINTS[selected_paint])
	_show_garage()


func _show_settings() -> void:
	active_screen = "settings"
	_reset_ui()
	var panel := _panel(ui_root, 64.0, 80.0, 520.0, 550.0)
	var stack := _vbox(panel, 26.0)
	_label(stack, "AYARLAR", 34, Color("#f1d0a6"))
	_label(stack, "Joystick hassasiyeti", 18, Color("#d6dce1"))
	var slider := HSlider.new()
	slider.min_value = 0.5
	slider.max_value = 1.8
	slider.step = 0.1
	slider.value = joystick_sensitivity
	slider.custom_minimum_size = Vector2(360.0, 40.0)
	slider.value_changed.connect(func(value: float): joystick_sensitivity = value)
	stack.add_child(slider)
	var motion_toggle := CheckBox.new()
	motion_toggle.text = "Kamera hareketini azalt"
	motion_toggle.button_pressed = reduced_motion
	motion_toggle.toggled.connect(func(value: bool): reduced_motion = value)
	stack.add_child(motion_toggle)
	_label(stack, "Kontroller: sol joystick / WASD • E: etkileşim • ESC: duraklat", 15, Color("#aeb8bf"))
	_menu_button(stack, "GERİ", _show_main_menu)


func _show_multiplayer() -> void:
	active_screen = "multiplayer"
	_reset_ui()
	var panel := _panel(ui_root, 64.0, 92.0, 540.0, 500.0)
	var stack := _vbox(panel, 28.0)
	_label(stack, "ÇOK OYUNCULU", 32, Color("#f1d0a6"))
	_label(stack, "Çevrimiçi servis bu prototipte etkin değil.", 20, Color("#d6dce1"))
	_label(stack, "Bu ekran mevcut olmayan bağlantı özelliklerini çalışıyormuş gibi göstermez.", 16, Color("#aeb8bf"))
	_menu_button(stack, "GERİ", _show_main_menu)


func _start_new_game() -> void:
	mission_index = 0
	credits = 250
	mission_complete = false
	player.position = Vector3(-3.0, 0.0, 12.0)
	vehicle.position = Vector3(1.0, 0.0, 12.0)
	driving = false
	player.visible = true
	_place_objective()
	_save_game()
	_show_game()
	_show_toast("Şehre hoş geldin. İlk hedefin: " + MISSION_NAMES[mission_index])


func _continue_game() -> void:
	var file := FileAccess.open("user://save.json", FileAccess.READ)
	if not file:
		_show_toast("Kayıt bulunamadı.")
		return
	var data: Variant = JSON.parse_string(file.get_as_text())
	if not data is Dictionary:
		_show_toast("Kayıt okunamadı; yeni oyun başlat.")
		return
	mission_index = int(data.get("mission_index", 0)) % MISSION_NAMES.size()
	credits = int(data.get("credits", 0))
	selected_paint = int(data.get("selected_paint", 0)) % PAINTS.size()
	var saved_position: Variant = data.get("player_position", [ -3.0, 0.0, 12.0 ])
	if saved_position is Array and saved_position.size() == 3:
		player.position = Vector3(float(saved_position[0]), float(saved_position[1]), float(saved_position[2]))
	vehicle.position = player.position + Vector3(4.0, 0.0, 0.0)
	driving = false
	player.visible = true
	_place_objective()
	_show_game()
	_show_toast("Kayıt yüklendi.")


func _save_game() -> void:
	var position_to_save := player.position
	if driving:
		position_to_save = vehicle.position
	var data := {
		"mission_index": mission_index,
		"credits": credits,
		"selected_paint": selected_paint,
		"player_position": [position_to_save.x, position_to_save.y, position_to_save.z],
	}
	var file := FileAccess.open("user://save.json", FileAccess.WRITE)
	if file:
		file.store_string(JSON.stringify(data))
	else:
		_show_toast("Kayıt yazılamadı: %s" % error_string(FileAccess.get_open_error()))


func _show_game() -> void:
	screen_mode = "playing"
	active_screen = "game"
	_reset_ui()
	_build_hud()
	camera.current = true
	_update_camera()


func _build_hud() -> void:
	hud_mission = _label(ui_root, "", 18, Color("#fff0d6"))
	hud_mission.position = Vector2(24.0, 20.0)
	hud_mission.custom_minimum_size = Vector2(520.0, 34.0)
	hud_mission.size = Vector2(520.0, 34.0)
	hud_status = _label(ui_root, "", 16, Color("#f1d0a6"))
	hud_status.position = Vector2(24.0, 58.0)
	hud_status.custom_minimum_size = Vector2(300.0, 30.0)
	hud_status.size = Vector2(300.0, 30.0)
	hud_speed = _label(ui_root, "", 18, Color("#fff0d6"))
	hud_speed.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
	hud_speed.position = Vector2(-210.0, 22.0)
	hud_speed.custom_minimum_size = Vector2(185.0, 32.0)
	hud_speed.size = Vector2(185.0, 32.0)
	_add_game_button("Ⅱ", Vector2(-82.0, 24.0), Vector2(58.0, 52.0), _toggle_pause, true)
	_add_joystick()
	_add_game_button("ETKİLEŞ", Vector2(-184.0, -178.0), Vector2(158.0, 64.0), _interact, false)
	_add_game_button("DASH / KORNA", Vector2(-184.0, -102.0), Vector2(158.0, 58.0), _action, false)
	_add_game_button("TELEFON", Vector2(-184.0, -30.0), Vector2(158.0, 52.0), _open_phone, false)
	toast_label = _label(ui_root, "", 18, Color("#ffe4b9"))
	toast_label.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM)
	toast_label.position = Vector2(-300.0, -112.0)
	toast_label.custom_minimum_size = Vector2(600.0, 42.0)
	toast_label.size = Vector2(600.0, 42.0)
	toast_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	toast_label.visible = false


func _add_joystick() -> void:
	joystick_base = Panel.new()
	joystick_base.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
	joystick_base.offset_left = 28.0
	joystick_base.offset_top = -184.0
	joystick_base.offset_right = 172.0
	joystick_base.offset_bottom = -40.0
	joystick_base.add_theme_stylebox_override("panel", _style(Color(0.04, 0.08, 0.11, 0.60), Color("#d5a878")))
	joystick_base.gui_input.connect(_on_joystick_input)
	ui_root.add_child(joystick_base)
	joystick_knob = Panel.new()
	joystick_knob.size = Vector2(58.0, 58.0)
	joystick_knob.position = Vector2(43.0, 43.0)
	joystick_knob.add_theme_stylebox_override("panel", _style(Color(0.85, 0.55, 0.34, 0.78), Color("#f4d0a2")))
	joystick_base.add_child(joystick_knob)


func _on_joystick_input(event: InputEvent) -> void:
	if event is InputEventScreenTouch:
		if event.pressed:
			_update_joystick(event.position)
		else:
			mobile_axis = Vector2.ZERO
			_reset_joystick_knob()
	elif event is InputEventScreenDrag:
		_update_joystick(event.position)
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		if event.pressed:
			_update_joystick(event.position)
		else:
			mobile_axis = Vector2.ZERO
			_reset_joystick_knob()
	elif event is InputEventMouseMotion and Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT):
		_update_joystick(event.position)


func _update_joystick(position: Vector2) -> void:
	var center := joystick_base.size * 0.5
	var radius := minf(joystick_base.size.x, joystick_base.size.y) * 0.38
	var offset := (position - center).limit_length(radius)
	mobile_axis = Vector2(offset.x / radius, -offset.y / radius).limit_length(1.0)
	joystick_knob.position = center + offset - joystick_knob.size * 0.5


func _reset_joystick_knob() -> void:
	joystick_knob.position = (joystick_base.size - joystick_knob.size) * 0.5


func _interact() -> void:
	if screen_mode != "playing":
		return
	if driving:
		_exit_vehicle()
		return
	var player_position := player.global_position
	if player_position.distance_to(MISSION_TARGETS[mission_index % MISSION_TARGETS.size()]) < 5.0:
		_complete_mission()
	elif player_position.distance_to(vehicle.global_position) < 4.5:
		_enter_vehicle()
	else:
		_show_toast("Yakında etkileşim noktası yok.")


func _enter_vehicle() -> void:
	driving = true
	player.visible = false
	player.set_collision_layer_value(1, false)
	player.set_collision_mask_value(1, false)
	vehicle.velocity = Vector3.ZERO
	_show_toast("Araca bindin. Joystick ile sür.")


func _exit_vehicle() -> void:
	driving = false
	player.global_position = vehicle.global_position + vehicle.global_transform.basis.x * 2.2 + Vector3(0.0, 0.1, 0.0)
	player.velocity = Vector3.ZERO
	player.visible = true
	player.set_collision_layer_value(1, true)
	player.set_collision_mask_value(1, true)
	_show_toast("Araçtan indin.")


func _complete_mission() -> void:
	credits += 350
	mission_index = (mission_index + 1) % MISSION_NAMES.size()
	_place_objective()
	_save_game()
	_show_toast("Görev tamamlandı • +₺350")
	_update_hud()


func _action() -> void:
	if driving:
		_show_toast("Korna çaldı.")
	elif dash_cooldown <= 0.0:
		var axis := _get_control_axis()
		var direction := Vector3(axis.x, 0.0, -axis.y)
		if direction.length_squared() < 0.05:
			direction = -player.global_transform.basis.z
		player.velocity.x = direction.normalized().x * 11.0
		player.velocity.z = direction.normalized().z * 11.0
		dash_cooldown = 1.2
		_show_toast("Hızlı adım!")
	else:
		_show_toast("Biraz bekle.")


func _toggle_pause() -> void:
	if screen_mode == "playing":
		screen_mode = "pause"
		_show_pause("HARİTA")
	elif screen_mode == "pause":
		_resume_game()


func _resume_game() -> void:
	screen_mode = "playing"
	_show_game()


func _open_phone() -> void:
	screen_mode = "pause"
	_show_pause("TELEFON")


func _show_pause(selected_tab: String) -> void:
	_reset_ui()
	var panel := _panel(ui_root, 70.0, 64.0, 750.0, 590.0)
	var stack := _vbox(panel, 16.0)
	_label(stack, "ŞEHİR MENÜSÜ", 30, Color("#f1d0a6"))
	var tabs := HBoxContainer.new()
	tabs.add_theme_constant_override("separation", 8)
	stack.add_child(tabs)
	for tab in ["HARİTA", "GÖREVLER", "ENVANTER", "TELEFON"]:
		var button := Button.new()
		button.text = tab
		button.custom_minimum_size = Vector2(155.0, 48.0)
		button.pressed.connect(_show_pause.bind(tab))
		tabs.add_child(button)
	var detail := _vbox(stack, 12.0)
	match selected_tab:
		"HARİTA":
			_label(detail, "Kıyı hattı  •  Çarşı  •  Galata çevresi", 20, Color("#d6dce1"))
			_label(detail, "Oyuncu: %.0f, %.0f  →  Hedef: %.0f, %.0f" % [
				player.position.x, player.position.z,
				MISSION_TARGETS[mission_index % MISSION_TARGETS.size()].x,
				MISSION_TARGETS[mission_index % MISSION_TARGETS.size()].z,
			], 18, Color("#e77b55"))
		"GÖREVLER":
			_label(detail, "AKTİF: %s" % MISSION_NAMES[mission_index % MISSION_NAMES.size()], 21, Color("#e77b55"))
			_label(detail, "İşaretli noktaya ulaş ve ETKİLEŞ düğmesine bas. Ödül: ₺350.", 18, Color("#d6dce1"))
		"ENVANTER":
			_label(detail, "CÜZDAN  ₺%d" % credits, 21, Color("#e7c77f"))
			_label(detail, "Telefon • Şehir haritası • Garaj anahtarı", 18, Color("#d6dce1"))
		"TELEFON":
			_label(detail, "KİŞİLER  •  GÖREVLER  •  HARİTA", 21, Color("#e77b55"))
			_label(detail, "Gelen bildirim yok. Telefon yalnızca oyun içi menülerle çalışır.", 18, Color("#d6dce1"))
	_spacer(stack, 4.0)
	_menu_button(stack, "KAYDET", _save_game)
	_menu_button(stack, "OYUNA DÖN", _resume_game, true)
	_menu_button(stack, "ANA MENÜ", _return_to_menu)


func _return_to_menu() -> void:
	_save_game()
	driving = false
	player.visible = true
	player.set_collision_layer_value(1, true)
	player.set_collision_mask_value(1, true)
	screen_mode = "menu"
	_show_main_menu()


func _show_toast(message: String) -> void:
	if not toast_label:
		return
	toast_label.text = message
	toast_label.visible = true
	toast_time = 2.4


func _set_menu_camera() -> void:
	menu_camera_origin = Vector3(20.0, 16.0, 25.0)
	camera.global_position = menu_camera_origin
	camera.look_at(Vector3(0.0, 4.0, 0.0), Vector3.UP)
	camera.fov = 58.0
	player.visible = true
	player.position = Vector3(-5.0, 0.0, 9.0)
	vehicle.position = Vector3(1.0, 0.0, 11.0)
	vehicle.rotation.y = 0.18


func _exit_game() -> void:
	get_tree().quit()


func _panel(parent: Control, x: float, y: float, width: float, height: float) -> PanelContainer:
	var panel := PanelContainer.new()
	panel.position = Vector2(x, y)
	panel.size = Vector2(width, height)
	panel.add_theme_stylebox_override("panel", _style(Color(0.035, 0.055, 0.07, 0.91), Color("#bd815f")))
	parent.add_child(panel)
	return panel


func _vbox(parent: Control, separation: float) -> VBoxContainer:
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", int(separation))
	if parent is PanelContainer:
		parent.add_child(box)
	else:
		box.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
		box.offset_left = 24.0
		box.offset_top = 20.0
		box.offset_right = -24.0
		box.offset_bottom = -20.0
		parent.add_child(box)
	return box


func _label(parent: Control, text: String, size: int, color: Color) -> Label:
	var label := Label.new()
	label.text = text
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_color", color)
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.custom_minimum_size.y = maxf(26.0, float(size) * 1.5)
	parent.add_child(label)
	return label


func _menu_button(parent: Control, text: String, callback: Callable, primary: bool = false) -> Button:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size = Vector2(340.0, 50.0)
	button.add_theme_font_size_override("font_size", 17)
	var normal_color := Color("#29343a") if not primary else Color("#8b4e3e")
	button.add_theme_stylebox_override("normal", _style(normal_color, Color("#d2a27a")))
	button.add_theme_stylebox_override("hover", _style(normal_color.lightened(0.15), Color("#f0c894")))
	button.add_theme_stylebox_override("pressed", _style(normal_color.darkened(0.18), Color("#f0c894")))
	button.add_theme_stylebox_override("disabled", _style(Color("#252a2d"), Color("#555b5e")))
	button.add_theme_color_override("font_color", Color("#f4eadb"))
	button.pressed.connect(callback)
	parent.add_child(button)
	return button


func _add_game_button(text: String, offset: Vector2, dimensions: Vector2, callback: Callable, top_right: bool) -> void:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size = dimensions
	button.size = dimensions
	button.add_theme_font_size_override("font_size", 16)
	button.add_theme_stylebox_override("normal", _style(Color(0.04, 0.07, 0.08, 0.75), Color("#d5a878")))
	button.add_theme_stylebox_override("pressed", _style(Color("#8b4e3e"), Color("#f0c894")))
	button.add_theme_color_override("font_color", Color("#fff0d6"))
	button.pressed.connect(callback)
	if top_right:
		button.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
		button.position = offset
	else:
		button.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT)
		button.position = offset
	ui_root.add_child(button)


func _style(background: Color, border: Color) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = background
	style.border_color = border
	style.set_border_width_all(2)
	style.set_corner_radius_all(8)
	style.content_margin_left = 16.0
	style.content_margin_right = 16.0
	style.content_margin_top = 8.0
	style.content_margin_bottom = 8.0
	return style


func _spacer(parent: Control, amount: float) -> void:
	var spacer := Control.new()
	spacer.custom_minimum_size.y = amount
	parent.add_child(spacer)
