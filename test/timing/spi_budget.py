"""Summarize the routed paths for the documented 8B mode-0 program."""
import argparse
import csv
import json
from pathlib import Path
import re
import sys


def number(pattern, report):
    match = re.search(pattern, report, re.MULTILINE)
    if match is None:
        raise ValueError(f'missing report field matching {pattern!r}')
    return float(match[1])


def analyze(path, period):
    sections = dict(section.split('\n', 1) for section in path.read_text().split('SPI ')[1:])
    latest = []
    for edge in ('rise', 'fall'):
        check = sections[f'miso {edge} max']
        # OpenSTA measures slack with an existing external input delay.
        # Adding that delay back yields the latest arrival from the launch edge.
        external = number(r'([-\d.]+)\s+[v^] input external delay', check)
        slack = number(r'([-\d.]+)\s+slack \(', check)
        latest.append(external + slack)

    def output_delay(name):
        return number(r'^\s*([\d.]+)\s+data arrival time', sections[f'{name} fall max'])

    cs, sclk = output_delay('cs'), output_delay('sclk')
    return dict(corner=path.parent.name, cs_fall_ns=cs, sclk_fall_ns=sclk,
                miso_rise_deadline_ns=latest[0], miso_fall_deadline_ns=latest[1],
                first_bit_budget_ns=min(latest) - cs,
                next_bit_budget_ns=period + min(latest) - sclk)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sta_step', type=Path, help='LibreLane OpenROAD.STAPostPNR step directory')
    args = parser.parse_args()
    # Derive the period and expected corners from this run, so an incomplete
    # analysis or a different clock constraint cannot silently reuse the table.
    cfg = json.loads((args.sta_step / 'config.json').read_text())
    paths = sorted(args.sta_step.glob('*/spi-miso.rpt'))
    if not paths or {p.parent.name for p in paths} != set(cfg['STA_CORNERS']):
        parser.error('missing or unexpected STA corner reports')
    rows = [analyze(p, float(cfg['CLOCK_PERIOD'])) for p in paths]
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({k: f'{v:.6f}' if isinstance(v, float) else v for k, v in row.items()})
