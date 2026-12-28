"""Apre l'exe, lo mette in uno stato, lo chiude come farebbe l'utente (WM_CLOSE), lo riapre e controlla."""
import ctypes as C, json, os, subprocess, sys, time
u=C.WinDLL("user32"); C.windll.shcore.SetProcessDpiAwareness(2); exe,dati=sys.argv[1:3]
os.makedirs(dati,exist_ok=True); json.dump({"porta":8871,"motore":"processore"},open(dati+r"\config.json","w")); F=dati+r"\finestra.json"
env={**os.environ,"UPMIX51_DATI":dati,"UPMIX51_PROVE":"1","UPMIX51_MOTORE":"processore"}
class R(C.Structure): _fields_=[(n,C.c_long) for n in "abcd"]
T=C.WINFUNCTYPE(C.c_int,C.c_void_p,C.c_void_p)
def apri():
    p=subprocess.Popen([exe],env=env)
    for _ in range(80):
        time.sleep(.25); t=[]
        def f(h,_):
            q=C.c_ulong(); u.GetWindowThreadProcessId(C.c_void_p(h),C.byref(q)); b=C.create_unicode_buffer(50); u.GetWindowTextW(C.c_void_p(h),b,50)
            if q.value==p.pid and b.value=="Upmix51" and u.IsWindowVisible(C.c_void_p(h)): t.append(C.c_void_p(h))
            return 1
        u.EnumWindows(T(f),0)
        if t: time.sleep(2.5); return p,t[0]
    p.kill(); raise SystemExit("ERRORE finestra non trovata")
def stato(h): r=R(); u.GetWindowRect(h,C.byref(r)); return bool(u.IsZoomed(h)),(r.a,r.b,r.c-r.a,r.d-r.b)
def chiudi(p,h): u.PostMessageW(h,0x10,0,0); p.wait(20)
err=0
def ok(n,c,d=""):
    global err; err+=not c; print("OK  " if c else "ERRORE",n,d,flush=True)
p,h=apri(); s0=stato(h); ok("prima volta: in finestra",not s0[0],s0)
u.ShowWindow(h,3); time.sleep(1); s1=stato(h); chiudi(p,h); p,h=apri(); s=stato(h); ok("riapre a tutto schermo",s==s1,(s1,s))
u.ShowWindow(h,9); time.sleep(1); s=stato(h); ok("tornando in finestra ha la grandezza di prima",s==s0,s)
u.MoveWindow(h,s0[1][0]+60,s0[1][1]+40,s0[1][2]-100,s0[1][3]-60,1); time.sleep(1); s1=stato(h); chiudi(p,h); p,h=apri(); s=stato(h); ok("ricorda posto e grandezza",s==s1,(s1,s))
u.ShowWindow(h,3); time.sleep(1); u.ShowWindow(h,6); time.sleep(1); chiudi(p,h); p,h=apri(); s=stato(h); ok("chiusa ridotta a icona dopo il tutto schermo",s[0] and not u.IsIconic(h),s); chiudi(p,h)
json.dump({"intero":False,"posto":[90000,90000,1200,800]},open(F,"w")); p,h=apri(); s=stato(h); ok("schermo staccato: torna visibile",s[1][0]<20000 and not s[0],s); chiudi(p,h)
open(F,"w").write("{rotto"); p,h=apri(); s=stato(h); ok("file rovinato: si apre lo stesso",not s[0],s); chiudi(p,h)
print("Prove non riuscite:",err)
