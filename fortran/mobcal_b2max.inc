c
c     ***************************************************************
c
c     The b2max search of a divided run (fourth record of mobcal.in).
c
c     MOBIL2 finds b2max at each velocity point by one trajectory per
c     step of b2. A trajectory of the search draws no random number
c     and depends on v and b alone, so in a divided run its result is
c     kept in a file every process of the run reads, one file per
c     step, in the directory the processes share: the one above a
c     worker's, the combining run's own. B2DIV is the loop of MOBIL2,
c     statement for statement, with B2STEP in the place of GSANG;
c     B2STEP reads the step if a process has evaluated it, evaluates
c     it if no process has begun to, and otherwise evaluates a step
c     further on that no process has begun, so that the processes
c     share the steps of a velocity point. A step evaluated and never
c     read by the loop leaves nothing in the output or in ifailc.
c     A run with no fourth record does not come here, and a divided
c     run comes here only if the directory its processes share holds
c     the file b2max-shared (B2ASK): the files cost more than the
c     trajectories of a small ion in helium, so whoever starts the
c     processes says whether they share. Without the file each
c     process makes the search of MOBIL2 itself.
c
      subroutine b2ask(ish)
      implicit double precision (a-h,m-z)
      common/split/iwtot,iwme,inum,inor,iclaim
      ish=0
      if(iwme.gt.0) open(19,file='../b2max-shared',status='old',
     ?iostat=ios)
      if(iwme.eq.0) open(19,file='b2max-shared',status='old',
     ?iostat=ios)
      if(ios.ne.0) return
      close(19)
      ish=1
      return
      end
c
c     ***************************************************************
c
      subroutine b2div(inp,pgst,b2max,cosx,ibstmx,rmaxx,dbst2,dbst22,
     ?mu,ro,eo,cang,iic,inatom,fp1,fp2,fp3,ang)
      implicit double precision (a-h,m-z)
      dimension pgst(100),b2max(100),cosx(0:ibstmx)
      common/printswitch/ip,it,iu1,iu2,iu3,iv,im2,im4,igs
      common/trajectory/sw1,sw2,dtsf1,dtsf2,cmin,ifail,ifailc,inwr
c
      do 3030 ig=inp,1,-1
      gst2=pgst(ig)*pgst(ig)
      v=dsqrt((gst2*eo)/(0.5d0*mu))
      ibst=dint(rmaxx/ro)-6
      if(ig.lt.inp)ibst=dint(b2max(ig+1)/dbst2)-6
      if(ibst.lt.0) ibst=0
      if(ip.eq.1) write(8,650) gst2,v
  650 format(/1x,'gst2 =',1pe11.4,1x,'v =',e11.4,/6x,'b',
     ?10x,'bst2',7x,'X ang',7x,'cos(X)',6x,'e ratio')
 3000 bst2=dbst2*dfloat(ibst)
      b=ro*dsqrt(bst2)
      call b2step(1,ig,ibst,ibstmx,v,b,bst2,dbst2,mu,ro,eo,cang,
     ?iic,inatom,fp1,fp2,fp3,erat,ang)
      cosx(ibst)=1.d0-dcos(ang)
      if(ip.eq.1) write(8,651) b,bst2,ang,cosx(ibst),erat
  651 format(1x,1pe11.4,6(1x,e11.4))
      if(ibst.lt.5) goto 3010
      if(cosx(ibst).lt.cmin.and.cosx(ibst-1).lt.cmin.and.
     ?cosx(ibst-2).lt.cmin.and.cosx(ibst-3).lt.cmin.and.
     ?cosx(ibst-4).lt.cmin) goto 3020
 3010 ibst=ibst+1
      if(ibst.gt.ibstmx) then
      write(8,653) ibstmx
  653 format(1x,'ibst greater than',i6)
      close (8)
      stop 1
      endif
      goto 3000
 3020 b2max(ig)=dfloat(ibst-5)*dbst2
      kt=0
 3040 b2max(ig)=b2max(ig)+dbst22
      kt=kt+1
      b=ro*dsqrt(b2max(ig))
      call b2step(2,ig,kt,99999,v,b,b2max(ig),dbst22,mu,ro,eo,cang,
     ?iic,inatom,fp1,fp2,fp3,erat,ang)
      if(1.d0-dcos(ang).gt.cmin) goto 3040
 3030 continue
      return
      end
c
c     ***************************************************************
c
      subroutine b2step(kind,ig,ks,ksmx,v,b,bsq,dstep,mu,ro,eo,cang,
     ?iic,inatom,fp1,fp2,fp3,erat,ang)
c
c     Step ks of velocity point ig. Kind 1 is a step of ro2: ks is
c     ibst and b2 = dstep*ks. Kind 2 is the tenth numbered ks after
c     them: bsq is its b2, one dstep more than that of the tenth
c     before. Returns the erat and ang GSANG gives at (v,b), and
c     prints and counts what GSANG would have there. ksmx is the
c     last ks a file is kept for.
c
      implicit double precision (a-h,m-z)
      character*32 fndat,fntmp
      logical lex
      common/printswitch/ip,it,iu1,iu2,iu3,iv,im2,im4,igs
      common/trajectory/sw1,sw2,dtsf1,dtsf2,cmin,ifail,ifailc,inwr
      common/angles/theta,phi,gamma
      common/split/iwtot,iwme,inum,inor,iclaim
c
      if(ks.gt.ksmx) goto 40
c     the step as a process of the run has left it
   10 call b2name(kind,iic,ig,ks,0,fndat,fntmp)
      call b2get(fndat,kind,iic,ig,ks,inatom,v,b,fp1,fp2,fp3,
     ?a,e,il,ifl,ios)
      if(ios.eq.0) goto 90
c     a file of that name left by another calculation is not
c     touched, and the step is evaluated here
      if(ios.eq.2) then
      call b2eval(v,b,a,e,il,ifl)
      goto 90
      endif
c     or evaluated here, if this process is the first to claim it:
c     the create is exclusive, so exactly one process does
      open(19,file=fntmp,form='unformatted',status='new',iostat=ios)
      if(ios.eq.0) then
      call b2eval(v,b,a,e,il,ifl)
      call b2put(fndat,fntmp,kind,iic,ig,ks,inatom,v,b,fp1,fp2,fp3,
     ?a,e,il,ifl)
      goto 90
      endif
c     another process is at it: take the first step after it that
c     no process has begun, no further on than one per process, and
c     look for this one again
      bq=bsq
      do 20 j=ks+1,min0(ks+iwtot-1,ksmx)
      if(kind.eq.1) bq=dstep*dfloat(j)
      if(kind.eq.2) bq=bq+dstep
      call b2name(kind,iic,ig,j,0,fndat,fntmp)
      inquire(file=fndat,exist=lex)
      if(lex) goto 20
      open(19,file=fntmp,form='unformatted',status='new',iostat=ios)
      if(ios.ne.0) goto 20
      bj=ro*dsqrt(bq)
      call b2eval(v,bj,a,e,il,ifl)
      call b2put(fndat,fntmp,kind,iic,ig,j,inatom,v,bj,fp1,fp2,fp3,
     ?a,e,il,ifl)
      goto 10
   20 continue
c     nothing further on to take: the step is evaluated here as
c     well, so that no process waits on one that has stopped
   40 call b2eval(v,b,a,e,il,ifl)
      if(ks.le.ksmx) then
      call b2name(kind,iic,ig,ks,1,fndat,fntmp)
      open(19,file=fntmp,form='unformatted',iostat=ios)
      if(ios.eq.0) call b2put(fndat,fntmp,kind,iic,ig,ks,inatom,v,b,
     ?fp1,fp2,fp3,a,e,il,ifl)
      endif
c     what GSANG does at this step in the loop of a serial run
   90 if(a.ne.9.d9) ang=a
      erat=e
      if(il.eq.1) write(8,105) b,v
  105 format(1x,'trajectory lost: b =',1pe11.4,' v =',e11.4)
      if(ifl.eq.1) then
      write(8,104) erat,v,b
  104 format(/1x,'energy not conserved: e ratio =',1pe11.4,
     ?' v =',e11.4,' b =',e11.4)
      write(8,109) 0.5d0*mu*v*v/eo,theta*cang,phi*cang,
     ?gamma*cang
  109 format(1x,'gst2 =',1pe11.4,' theta =',e11.4,' phi =',
     ?e11.4,' gamma =',e11.4)
      if(ip.eq.1) write(8,102)
  102 format()
      ifailc=ifailc+1
      if(ifailc.eq.ifail) stop 1
      endif
      return
      end
c
c     ***************************************************************
c
      subroutine b2eval(v,b,a,e,il,ifl)
c
c     One trajectory of the search with GSANG silent: nothing
c     printed, nothing counted, no stop. il is 1 if it was lost, ifl
c     is 1 if energy was not conserved, and a is 9.d9 if GSANG left
c     the angle as it found it.
c
      implicit double precision (a-h,m-z)
      common/b2quiet/iqsr,iqlost,iqfail
      iqsr=1
      iqlost=0
      iqfail=0
      a=9.d9
      call gsang(v,b,e,a,d1,istep)
      iqsr=0
      il=iqlost
      ifl=iqfail
      return
      end
c
c     ***************************************************************
c
      subroutine b2name(kind,iic,ig,ks,ipriv,fndat,fntmp)
c
c     The file of a step, b2max-<set>-<point>-u<ks>.dat or -t<ks>.dat,
c     in the directory above a worker's or in the combining run's
c     own, and the name it is written under before it is complete:
c     .tmp, whose creation is the claim, or .p<w> if ipriv is 1.
c
      implicit double precision (a-h,m-z)
      character*32 fndat,fntmp
      character*20 fn
      character*5 ext
      common/split/iwtot,iwme,inum,inor,iclaim
      if(kind.eq.1) write(fn,'(a,i3.3,a,i3.3,a,i5.5)') 'b2max-',iic,
     ?'-',ig,'-u',ks
      if(kind.eq.2) write(fn,'(a,i3.3,a,i3.3,a,i5.5)') 'b2max-',iic,
     ?'-',ig,'-t',ks
      ext='.tmp'
      if(ipriv.eq.1) write(ext,'(a,i3.3)') '.p',iwme
      if(iwme.eq.0) then
      fndat=fn//'.dat'
      fntmp=fn//ext
      else
      fndat='../'//fn//'.dat'
      fntmp='../'//fn//ext
      endif
      return
      end
c
c     ***************************************************************
c
      subroutine b2get(fndat,kind,iic,ig,ks,inatom,v,b,fp1,fp2,fp3,
     ?a,e,il,ifl,ios)
c
c     Reads the file of a step. ios is 0 if it was read, 1 if there
c     is none or it cannot be read, and 2 if it is of another step,
c     velocity, impact parameter or ion: another calculation, whose
c     processes share the directory, left it.
c
      implicit double precision (a-h,m-z)
      character*32 fndat
      logical lex
      ios=1
      inquire(file=fndat,exist=lex)
      if(.not.lex) return
      open(19,file=fndat,form='unformatted',status='old',iostat=ios)
      if(ios.ne.0) goto 10
      read(19,iostat=ios) jset,jkind,jg,jn,jatom,fv,fb,f1,f2,f3,
     ?a,e,il,ifl,jw
      close(19)
      if(ios.ne.0) goto 10
      if(jset.ne.iic.or.jkind.ne.kind.or.jg.ne.ig.or.jn.ne.ks.or.
     ?jatom.ne.inatom.or.fv.ne.v.or.fb.ne.b.or.f1.ne.fp1.or.
     ?f2.ne.fp2.or.f3.ne.fp3) ios=2
      return
   10 ios=1
      return
      end
c
c     ***************************************************************
c
      subroutine b2put(fndat,fntmp,kind,iic,ig,ks,inatom,v,b,fp1,fp2,
     ?fp3,a,e,il,ifl)
c
c     Writes a step to unit 19, open on fntmp, and gives the file its
c     name. If the name is taken or the file cannot be renamed the
c     temporary file is removed and the step stays with this process.
c
      implicit double precision (a-h,m-z)
      character*32 fndat,fntmp
      common/split/iwtot,iwme,inum,inor,iclaim
      write(19,iostat=ios) iic,kind,ig,ks,inatom,v,b,fp1,fp2,fp3,
     ?a,e,il,ifl,iwme
      close(19,iostat=ios)
      call rename(fntmp,fndat,ist)
      if(ist.ne.0) then
      open(19,file=fntmp,status='old',iostat=ios)
      if(ios.eq.0) close(19,status='delete',iostat=ios)
      endif
      return
      end
