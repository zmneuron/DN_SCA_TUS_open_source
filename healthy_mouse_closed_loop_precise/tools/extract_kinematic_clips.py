"""Rebuild LF video crops and wheel records from the first trial in each public archive.

Supply a cache for HTTP byte ranges, or a directory already containing complete
ANIMAL.tar.gz files. Only the needed archive prefix is requested.
"""
import argparse
import hashlib
import io
import json
import struct
import tarfile
from pathlib import Path
from urllib.request import Request, urlopen
import zlib

import h5py
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MIC = 2**20
ANIMALS = {
    '220205_f57': ('2022.04.28_002', 255, 'ea568b2b86f31620326ff94a52cc9fc3de4778c21aa40ec92614cd0473f94067', '328cd931ad0ad852d0dcb831fef2af16'),
    '220716_f67': ('2022.09.13_003', 287, '92c97e55c24497628cc731d2dee10234b5f1b1604c1be6f1a36973ed70d0ca9b', '3c95db2ee84c33949dafccad9c65c1ea'),
}


def download_prefix(animal, cache):
    archive = cache / f'{animal}.tar.gz'
    if archive.exists():
        return tarfile.open(archive, 'r|gz')
    cache.mkdir(parents=True, exist_ok=True)
    decompressor = zlib.decompressobj(31)
    temp_tar = cache / (animal + '.prefix.tar')
    with temp_tar.open('wb') as target:
        for i in range(36):
            lo, hi = i * 10 * MIC, (i + 1) * 10 * MIC - 1
            chunk = cache / (animal.split('_')[-1] + '-' + str(i))
            if not chunk.exists():
                url = f'https://zenodo.org/records/19708054/files/{animal}.tar.gz?download=1&precisepart={i}'
                with urlopen(Request(url, headers={'Range': f'bytes={lo}-{hi}'}), timeout=90) as response:
                    if response.status != 206 or not response.headers['Content-Range'].startswith(f'bytes {lo}-{hi}/'):
                        raise ValueError('Invalid range response')
                    content = response.read()
                if len(content) != hi-lo+1:
                    raise ValueError('Incomplete range')
                part = chunk.with_suffix('.part')
                part.write_bytes(content)
                part.replace(chunk)
            if chunk.stat().st_size != hi-lo+1:
                raise ValueError(f'Invalid cached range size at {chunk}')
            target.write(decompressor.decompress(chunk.read_bytes()))
    return tarfile.open(temp_tar, 'r|')


def movie(stream, y0, expected_hash):
    header = stream.read(4096)
    marker = header.find(b'movi')
    if marker < 0:
        raise ValueError('Missing AVI movi list')
    # Stream mode does not seek backwards inside the tar member.
    buf = io.BytesIO(header[marker + 4:])
    def read(n):
        prefix = buf.read(n)
        return prefix + stream.read(n - len(prefix))
    crops, rung_strips = [], []
    digest = hashlib.sha256()
    for i in range(2640):
        name, size = struct.unpack('<4sI', read(8))
        if name not in (b'00dc', b'00db'):
            raise ValueError(f'Unexpected AVI chunk {name!r} preceding frame {i}')
        jpeg = read(size)
        if size % 2:
            read(1)
        if i >= 2160:
            digest.update(jpeg)
            frame = np.asarray(Image.open(io.BytesIO(jpeg)).convert('L')).T
            crops.append(frame[y0:y0 + 145, 400:700].copy())
            rung_strips.append(frame[200:245, 200:650].mean(axis=0))
    if digest.hexdigest() != expected_hash:
        raise ValueError('Unexpected original frame digest')
    return np.array(crops), np.array(rung_strips, np.float32)


def decode_wheel(file):
    time = file['info/1/values'][:]
    a = file['data'][1].astype(bool)
    b = file['data'][0].astype(bool)
    bits = (a ^ b) | (b.astype(np.int8) << 1)
    delta = np.diff(bits) % 4
    delta[delta == 3] = -1
    i = np.flatnonzero(delta != 0) + 1
    # Full-session edge list preserves negative transitions and traceability.
    return dict(wheel_edge_daq_s=time[i], wheel_delta_count=-delta[i - 1])


def one_animal(animal, cache, dest):
    folder, y0, expected_hash, archive_md5 = ANIMALS[animal]
    trial = f'{animal}/{folder}/locomotionEphys2Motor60sec_000'
    fields, sources = {}, {}
    with download_prefix(animal, cache) as tar:
        for member in tar:
            if member.name.startswith(trial + '/'):
                item = member.name[len(trial) + 1:]
                if item == 'CameraGigEBehavior/video_000.avi':
                    with tar.extractfile(member) as clip:
                        fields['paw_crop'], fields['rung_strip'] = movie(clip, y0, expected_hash)
                elif item in ('RotaryEncoder.ma', 'CameraGigEBehavior/daqResult.ma'):
                    blob = tar.extractfile(member).read()
                    sources[item] = hashlib.sha256(blob).hexdigest()
                    with h5py.File(io.BytesIO(blob), 'r') as f:
                        if item == 'RotaryEncoder.ma':
                            fields.update(decode_wheel(f))
                        else:
                            t = f['info/1/values'][:]
                            trace = f['data'][0].astype(bool)
                            fields['exposure_rise_daq_s'] = t[np.flatnonzero(trace[1:] & ~trace[:-1]) + 1]
                if 'paw_crop' in fields and 'wheel_edge_daq_s' in fields and 'exposure_rise_daq_s' in fields:
                    break
    if len(fields) != 5:
        raise ValueError(f'Incomplete archive {animal}')
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f'{animal}_kinematic_clip.npz'
    np.savez_compressed(out, **fields, frame=np.arange(2160, 2640), crop_xy0=np.array([400, y0]))
    return dict(animal=animal, archive_md5_publisher=archive_md5, trial=trial,
                sha256_original_JPEGs_in_frame_order=expected_hash, frame_count=480,
                sha256_complete_DAQ_members=sources, bytes=out.stat().st_size,
                sha256_clip=hashlib.sha256(out.read_bytes()).hexdigest())


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', required=True, type=Path)
    p.add_argument('--out', type=Path, default=ROOT/'data')
    options = p.parse_args()
    rows = [one_animal(animal, options.cache, options.out) for animal in ANIMALS]
    (options.out/'video_source_manifest.json').write_text(json.dumps(rows, indent=2) + '\n')
