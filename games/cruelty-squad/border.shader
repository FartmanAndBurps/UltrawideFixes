shader_type canvas_item;

// Work in original texture pixels at the current height scale.
// Mirror only the edge strips between the corner detail and center art.
const float CENTER = 640.0;
const float STRIP_INNER = 310.0;
const float STRIP_OUTER = 370.0;
const float STRIP_WIDTH = 60.0;

float border_source_x(float x, float extra) {
	float center_distance = abs(x - (CENTER + extra));
	float source_distance = center_distance;

	if (center_distance >= STRIP_OUTER + extra) {
		source_distance -= extra;
	} else if (center_distance > STRIP_INNER) {
		float span = STRIP_WIDTH + extra;
		// An odd number of traversals joins both ends without a jump.
		float repeats = floor(extra / (2.0 * STRIP_WIDTH) + 0.5);
		float phase = (center_distance - STRIP_INNER) / span * (1.0 + 2.0 * repeats);
		float mirrored = 1.0 - abs(mod(phase, 2.0) - 1.0);
		source_distance = STRIP_INNER + STRIP_WIDTH * mirrored;
	}
	return CENTER + (x < CENTER + extra ? -source_distance : source_distance);
}

void fragment() {
	vec2 uv = UV;
	float width = 720.0 * SCREEN_PIXEL_SIZE.y / SCREEN_PIXEL_SIZE.x;
	if (width > 1280.01) {
		uv.x = border_source_x(uv.x * width, (width - 1280.0) * 0.5) / 1280.0;
	}
	COLOR *= texture(TEXTURE, uv);
}
