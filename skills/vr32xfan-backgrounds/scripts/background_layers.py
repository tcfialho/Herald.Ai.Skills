import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def rgb(value):
    channels = tuple(int(channel) for channel in value.split(','))
    if len(channels) != 3 or any(channel < 0 or channel > 255 for channel in channels):
        raise argparse.ArgumentTypeError('Use three RGB values between 0 and 255.')
    return channels


def parse_arguments():
    parser = argparse.ArgumentParser(description='Reproduce the approved Big Forest layered composition for vr32xfan.')
    parser.add_argument('action', choices=['prepare', 'compose', 'verify'])
    parser.add_argument('--recipe', choices=['big-forest-v3'], required=True,
                        help='Explicitly select this scene-specific recipe; it is not a general background layout.')
    parser.add_argument('--original', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--generated', type=Path)
    parser.add_argument('--scale', type=int, default=4)
    parser.add_argument('--green-start', type=int, default=88)
    parser.add_argument('--solid-start', type=int, default=128)
    parser.add_argument('--alpha-start', type=int, default=224)
    parser.add_argument('--haze-start', type=int, default=80)
    parser.add_argument('--guide-width', type=int, default=2048)
    parser.add_argument('--guide-height', type=int, default=704)
    parser.add_argument('--sky-color', type=rgb, default=(0, 72, 255))
    parser.add_argument('--ground-color', type=rgb, default=(0, 109, 0))
    return parser.parse_args()


def save_new(image, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('xb') as output:
        image.save(output, format='PNG')


def prepare(original, arguments):
    guide = Image.fromarray(original[:arguments.green_start, :, :3]).resize(
        (arguments.guide_width, arguments.guide_height), Image.Resampling.NEAREST
    )
    save_new(guide, arguments.output)
    return {'guide_size': guide.size, 'output': str(arguments.output.resolve())}


def restore_blue(sky, original, arguments):
    sky_blue = np.array(arguments.sky_color, dtype=np.float32)
    clear = np.all(original[:arguments.green_start, :, :3] == sky_blue, axis=2).astype(np.uint8)
    clear = cv2.erode(clear, np.ones((7, 7), np.uint8))
    clear = cv2.resize(clear, (sky.shape[1], sky.shape[0]), interpolation=cv2.INTER_NEAREST)
    generated_clear = (sky[:, :, 0] < 30) & (sky[:, :, 1] < 120)
    samples = sky[(clear == 1) & generated_clear]
    if not len(samples):
        raise ValueError('No corresponding clear-blue samples; inspect palette and generated layout.')
    background = np.median(samples, axis=0)
    weight = np.clip((85 - sky[:, :, 0]) / 55, 0, 1)
    sky += (sky_blue - background) * weight[:, :, None]
    sky[generated_clear & (clear == 1)] = sky_blue


def restore_haze(sky, original, arguments):
    first_row = arguments.haze_start * arguments.scale
    last_row = arguments.green_start * arguments.scale
    for row in range(first_row, last_row):
        source_row = min(arguments.green_start - 1, row // arguments.scale)
        haze_color = original[source_row, :, :3].mean(axis=0)
        blend = ((row - first_row) / (last_row - first_row - 1)) ** 1.5
        sky[row] = sky[row] * (1 - blend) + haze_color * blend


def compose(original, arguments):
    if arguments.generated is None:
        raise ValueError('--generated is required for compose.')
    artwork = np.asarray(Image.open(arguments.generated).convert('RGB'))
    width = original.shape[1] * arguments.scale
    sky_end = arguments.green_start * arguments.scale
    solid_start = arguments.solid_start * arguments.scale
    alpha_start = arguments.alpha_start * arguments.scale
    sky = cv2.resize(artwork, (width, sky_end), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
    restore_blue(sky, original, arguments)
    restore_haze(sky, original, arguments)
    colors = original[arguments.green_start:arguments.solid_start, :, :3].mean(axis=1)
    colors[0] = original[arguments.green_start, :, :3].mean(axis=0)
    gradient = cv2.resize(colors[:, None, :], (1, solid_start - sky_end), interpolation=cv2.INTER_LINEAR)
    gradient[:arguments.scale] = colors[0]
    gradient[-arguments.scale:] = arguments.ground_color
    composed = np.zeros((original.shape[0] * arguments.scale, width, 4), dtype=np.uint8)
    composed[:sky_end, :, :3] = np.clip(np.rint(sky), 0, 255).astype(np.uint8)
    composed[sky_end:solid_start, :, :3] = np.rint(gradient).astype(np.uint8)
    composed[solid_start:alpha_start, :, :3] = arguments.ground_color
    composed[:alpha_start, :, 3] = 255
    verify_pixels(composed, original, arguments)
    save_new(Image.fromarray(composed), arguments.output)
    return verify(original, arguments)


def verify_pixels(composed, original, arguments):
    sky_end = arguments.green_start * arguments.scale
    solid_start = arguments.solid_start * arguments.scale
    alpha_start = arguments.alpha_start * arguments.scale
    expected = (original.shape[0] * arguments.scale, original.shape[1] * arguments.scale, 4)
    first_green = np.rint(original[arguments.green_start, :, :3].mean(axis=0)).astype(np.uint8)
    checks = {
        'dimensions': composed.shape == expected,
        'opaque_above_cutoff': bool(np.all(composed[:alpha_start, :, 3] == 255)),
        'transparent_below_cutoff': bool(np.all(composed[alpha_start:] == 0)),
        'first_green_row': bool(np.all(composed[sky_end, :, :3] == first_green)),
        'uniform_ground': bool(np.all(composed[solid_start:alpha_start, :, :3] == arguments.ground_color)),
        'no_opaque_black': not bool(np.any(np.all(composed[:alpha_start, :, :3] == 0, axis=2))),
    }
    failures = [name for name, passed in checks.items() if not passed]
    if failures:
        raise ValueError('Failed validation: ' + ', '.join(failures))
    return checks


def verify(original, arguments):
    image = Image.open(arguments.output)
    if image.mode != 'RGBA':
        raise ValueError('Expected a PNG with RGBA pixels.')
    composed = np.asarray(image)
    checks = verify_pixels(composed, original, arguments)
    reference = original[:arguments.green_start, :, :3]
    reduced = cv2.resize(composed[:arguments.green_start * arguments.scale, :, :3],
                         (reference.shape[1], reference.shape[0]), interpolation=cv2.INTER_AREA)
    reference_mask = (reference[:, :, 0] > 90) & (reference[:, :, 1] > 90)
    generated_mask = (reduced[:, :, 0] > 90) & (reduced[:, :, 1] > 90)
    union = np.count_nonzero(reference_mask | generated_mask)
    overlap = np.count_nonzero(reference_mask & generated_mask) / union if union else None
    return {'output': str(arguments.output.resolve()), 'size': image.size, 'checks': checks,
            'bright_region_mask_iou': round(overlap, 4) if overlap is not None else None,
            'sha256': hashlib.sha256(arguments.output.read_bytes()).hexdigest()}


def main():
    arguments = parse_arguments()
    original_bytes = arguments.original.read_bytes()
    original = np.asarray(Image.open(arguments.original).convert('RGBA'))
    if not (0 <= arguments.haze_start < arguments.green_start < arguments.solid_start
            < arguments.alpha_start <= original.shape[0]) or arguments.scale < 1:
        raise ValueError('Invalid source boundaries or scale.')
    if arguments.action != 'verify' and arguments.output.exists():
        raise FileExistsError(f'Output already exists: {arguments.output}')
    actions = {'prepare': prepare, 'compose': compose, 'verify': verify}
    result = actions[arguments.action](original, arguments)
    if arguments.original.read_bytes() != original_bytes:
        raise RuntimeError('Original changed during this operation.')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
