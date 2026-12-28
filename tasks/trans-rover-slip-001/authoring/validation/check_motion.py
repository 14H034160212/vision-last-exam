"""Author-side check of one optical matching method. Does not read the answer key.

Run with Python 3.11+, NumPy, SciPy, OpenCV and ffmpeg. Standard output is
the candidate answer. The optional --source check takes slip_detection.zip
or an extracted directory and runs only after solving from the task input.
The UTC readings in checkpoints.csv were transcribed from the source JPEGs.
Source: J. Lightholder et al., Barefoot Rover BST110 Material Data (2021),
https://doi.org/10.5281/zenodo.5033623 (https://creativecommons.org/licenses/by/4.0/).
The table uses linear interpolation at the displayed millisecond times.
"""

import argparse
import csv
import io
import json
import re
import subprocess
import sys
import zipfile
from decimal import Decimal
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.signal import correlate

TASK = Path(__file__).resolve().parents[2]
MEDIA = TASK / "environment/assets/input.mp4"
CHECKPOINTS = (0, 4, 8, 11)


def records():
    table = []
    for line in (TASK / "instruction.md").read_text(encoding="utf-8").splitlines():
        if re.match(r"^\| \d+ \|", line):
            number, *row = line.strip("|").split("|")
            assert int(number) == len(table) + 1 and len(row) == 4
            table.append([int(Decimal(v) * 100) for v in row])
    assert len(table) == 30
    return table


def box_sums(image, h, w):
    integral = np.pad(image.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return integral[h:, w:] - integral[h:, :-w] - integral[:-h, w:] + integral[:-h, :-w]


def zncc(search, template):
    # Recover integer dot products before centering. Some peaks are close
    # enough that a single-precision normalized score is undesirable.
    dot = correlate(search.astype(float), template.astype(float), mode="valid", method="fft")
    assert np.max(abs(dot - np.rint(dot))) < 1e-4
    n = template.size
    sx = box_sums(search, *template.shape)
    sy = template.sum()
    xx = n * box_sums(search**2, *template.shape) - sx**2
    yy = n * (template**2).sum() - sy**2
    xy = n * np.rint(dot).astype(np.int64) - sx * sy
    assert xx.min() > 0 and yy > 0
    return xy / np.sqrt(xx.astype(float) * yy)


def optical():
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(MEDIA),
            "-an",
            "-vf",
            "extractplanes=y",
            "-pix_fmt",
            "gray",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    images = np.frombuffer(raw, np.uint8).reshape(30, 12, 480, 640)
    rows = []
    gaps = []
    for clip in images:
        # The first gradient column represents image x=2.
        g = clip[:, :, 4:].astype(np.int64) - clip[:, :, :-4]
        row = []
        for top, bottom, limit, checkpoints in [
            (320, 450, 30, (4, 8, 11)),
            (45, 205, 45, (11,)),
        ]:
            position = 0
            for k in range(1, 12):
                template = g[k - 1, top:bottom, 50:386]
                search = g[k, top - limit : bottom + limit]
                score = zncc(search, template)
                assert score.shape == (2 * limit + 1, 301)
                best, runner = np.partition(score.ravel(), -2)[-2:][::-1]
                gaps.append(float(best - runner))
                position += int(score.argmax()) % 301 - 50
                if k in checkpoints:
                    row.append(position)
        rows.append(row)
    assert min(gaps) > 1e-10, "ambiguous local translation"
    print(f"{len(gaps)} comparisons, smallest peak gap {min(gaps):.8g}", file=sys.stderr)
    return rows


def match(x, y):
    # Squared norms sum to the same constant for every permutation.
    # Maximize the dot products, clearing the two common denominators.
    travel = sum(r[2] for r in x) * sum(r[2] for r in y)
    rotation = sum(r[3] for r in x) * sum(r[3] for r in y)
    assert min(travel, rotation) > 0
    weights = [
        [rotation * sum(a[k] * b[k] for k in range(3)) + travel * a[3] * b[3] for b in y] for a in x
    ]
    # The floating-point solver only proposes a permutation.
    p = linear_sum_assignment(np.asarray(weights, dtype=float), maximize=True)[1].tolist()
    # Assigning clip i the record now held by j costs loss[i][j].
    # Every different permutation is a union of nontrivial cycles.
    # Exclude self edges and find the cheapest nonempty cycle with integer arithmetic.
    n = len(p)
    loss = [
        [weights[i][p[i]] - weights[i][p[j]] if i != j else float("inf") for j in range(n)]
        for i in range(n)
    ]
    for k in range(n):
        for i in range(n):
            for j in range(n):
                loss[i][j] = min(loss[i][j], loss[i][k] + loss[k][j])
    margin = min(loss[i][i] for i in range(n))
    assert isinstance(margin, int) and margin > 0, "no unique optimum certified"
    print(f"Minimum increase in squared error = {2 * margin}/{travel * rotation}", file=sys.stderr)
    return [j + 1 for j in p]


def check_source(path, table, answer):
    """Replay the UTC transcription and check provenance separately from the solver."""
    with Path(__file__).with_name("checkpoints.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    archive = zipfile.ZipFile(path) if path.is_file() else None
    names = archive.namelist() if archive else list(path.rglob("*"))
    files = {Path(key).name: key for key in names}

    def read(name):
        key = files[name]
        return archive.read(key) if archive else key.read_bytes()

    cap = cv2.VideoCapture(str(MEDIA))
    try:
        for record, row in enumerate(rows, 1):
            assert int(row["record"]) == record
            t = np.array([int(row[f"utc_ms_{k}"]) for k in CHECKPOINTS]) / 1000
            assert np.all(np.diff(t) > 0)
            values = []
            for name, column in (("stringpot", 2), ("wheel", 7)):
                data = np.load(io.BytesIO(read(f"{row['run']}_{name}.npy")), allow_pickle=False)
                v = data[:, column]
                if name == "wheel":
                    v = np.unwrap(v, period=360)
                assert data[0, 0] <= t[0] < t[-1] <= data[-1, 0]
                samples = np.interp(t, data[:, 0], v)
                values.extend((samples[1:] if name == "stringpot" else samples[-1:]) - samples[0])
            assert np.rint(np.array(values) * 100).tolist() == table[record - 1]
            for k in CHECKPOINTS:
                jpg = cv2.imdecode(
                    np.frombuffer(read(row[f"jpeg_{k}"]), np.uint8), cv2.IMREAD_GRAYSCALE
                )
                cap.set(cv2.CAP_PROP_POS_FRAMES, 12 * answer.index(record) + k)
                ok, image = cap.read()
                assert ok
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
                assert cv2.absdiff(gray, jpg[:, -640:]).mean() < 2
        assert len(rows) == 30
    finally:
        cap.release()
        if archive:
            archive.close()
    print("Verified 120 image crops and 120 table values", file=sys.stderr)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    data = records()
    result = match(optical(), data)
    if args.source:
        check_source(args.source, data, result)
    print(json.dumps({"records": result}))
