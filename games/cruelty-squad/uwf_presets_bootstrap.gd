extends Node

const STOCK_PACK_SIZE = 535176000

func _init():
	var directory = OS.get_executable_path().get_base_dir()
	var stock = File.new()
	if stock.open(directory.plus_file("crueltysquad.pck"), File.READ) != OK:
		push_error("UltrawideFixes: could not open the stock crueltysquad.pck. Supplemental pack skipped.")
		return

	var size = stock.get_len()
	stock.close()
	if size != STOCK_PACK_SIZE:
		push_error("UltrawideFixes: stock crueltysquad.pck has an unexpected size. Supplemental pack skipped.")
		return

	var pack = directory.plus_file("uwf_presets.pck")
	if not ProjectSettings.load_resource_pack(pack, true):
		push_error("UltrawideFixes: could not mount " + pack)
