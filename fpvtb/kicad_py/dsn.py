"""Runs under KiCad's bundled Python (pcbnew). Two modes:

  dsn.py export <board.kicad_pcb> <out.dsn> <net> [<net> ...]
      Delete every track and via on the given nets, save the stripped board
      next to the DSN, and export Specctra DSN for the autorouter.
  dsn.py import <stripped.kicad_pcb> <in.ses> <out.kicad_pcb>
      Import a routed Specctra session and save the result.
"""
import sys

import pcbnew


def export(pcb, dsn, nets):
    board = pcbnew.LoadBoard(pcb)
    removed = 0
    for t in list(board.GetTracks()):
        if t.GetNetname() in nets:
            board.Remove(t)
            removed += 1
    if not removed:
        sys.exit(f"no tracks on {nets}")
    stripped = dsn[:-4] + ".stripped.kicad_pcb"
    board.Save(stripped)
    if not pcbnew.ExportSpecctraDSN(board, dsn):
        sys.exit("DSN export failed")
    print(f"removed={removed}")


def import_(pcb, ses, out):
    board = pcbnew.LoadBoard(pcb)
    if not pcbnew.ImportSpecctraSES(board, ses):
        sys.exit("SES import failed")
    board.Save(out)


if __name__ == "__main__":
    if sys.argv[1] == "export":
        export(sys.argv[2], sys.argv[3], set(sys.argv[4:]))
    else:
        import_(sys.argv[2], sys.argv[3], sys.argv[4])
