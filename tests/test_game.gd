extends SceneTree


func _initialize() -> void:
	call_deferred("_run_tests")


func _run_tests() -> void:
	var game_scene := load("res://main.tscn") as PackedScene
	assert(game_scene != null, "Main game scene should load.")
	var game := game_scene.instantiate()
	root.add_child(game)
	await process_frame

	assert(game.get("screen_mode") == "menu", "Game should start in the main menu.")
	game.call("_start_new_game")
	assert(game.get("screen_mode") == "playing", "New Game should open gameplay.")

	var player: CharacterBody3D = game.get("player")
	var vehicle: CharacterBody3D = game.get("vehicle")
	var marker: Node3D = game.get("objective_marker")
	player.global_position = marker.global_position
	game.call("_interact")
	assert(game.get("mission_index") == 1, "Reaching a mission marker should advance the mission.")
	assert(game.get("credits") == 600, "Completing a mission should award credits.")

	player.global_position = vehicle.global_position
	game.call("_interact")
	assert(game.get("driving"), "Interaction near the car should enter it.")
	game.call("_interact")
	assert(not game.get("driving"), "Interaction while driving should exit the car.")

	game.call("_toggle_pause")
	assert(game.get("screen_mode") == "pause", "Pause should show the pause menu.")
	game.call("_resume_game")
	assert(game.get("screen_mode") == "playing", "Resume should return to gameplay.")

	print("Game integration checks passed.")
	quit(0)
