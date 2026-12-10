from pathlib import Path
import sys

if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    name=Path(sys.executable if getattr(sys,'frozen',False) else sys.argv[0]).stem.lower()
    if sys.argv[1:2] == ['--publication-check']:
        from magister_verbatim.publication_smoke import main
        sys.argv.pop(1)
    elif sys.platform == 'darwin' and sys.argv[1:2] == ['--macos-check']:
        from magister_verbatim.macos_smoke import main
        sys.argv.pop(1)
    elif name == 'magisterverbatim-worker' or (sys.platform == 'darwin' and sys.argv[1:2] == ['--worker']):
        from magister_verbatim.worker import main
        if sys.argv[1:2] == ['--worker']:
            sys.argv.pop(1)
    elif name == 'magisterverbatim-prepare' or (sys.platform == 'darwin' and sys.argv[1:2] == ['--prepare-models']):
        from magister_verbatim.prepare_gui import main
        if sys.argv[1:2] == ['--prepare-models']:
            sys.argv.pop(1)
    else:
        from magister_verbatim.gui import main
    raise SystemExit(main())
