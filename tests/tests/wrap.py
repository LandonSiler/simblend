import sys,os
sys.argv=sys.argv[sys.argv.index('--')+1:]
code=0
try:
    with open(sys.argv[0],encoding='utf-8') as f: text=f.read()
    exec(compile(text,sys.argv[0],'exec'),{'__name__':'__main__','__file__':sys.argv[0]})
except BaseException:
    import traceback; traceback.print_exc(); print('FAIL the test itself stopped'); code=1
sys.stdout.flush(); sys.stderr.flush(); os._exit(code)
