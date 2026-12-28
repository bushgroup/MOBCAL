c
c     ***************************************************************
c
c     The projection and hard-sphere pass of a divided run (fourth
c     record of mobcal.in), made once per coordinate set.
c
c     MOBIL4 draws five numbers per trajectory, RANTATE's three and
c     the two of the impact point, whatever becomes of the
c     trajectory, and MOBIL2 sets the angles and the coordinates it
c     starts from itself. So a process that has no use for the
c     cross sections of the pass can leave it to another and move the
c     random stream past its 5*inum draws. Where the directory the
c     processes share (the one above a worker's, the combining run's
c     own) holds the file hspass-shared, one worker makes the pass of
c     a coordinate set, by claiming it first, and leaves its result
c     in that directory; the others say so in one line and go on; and
c     the combining run prints from the result what MOBIL4 printed.
c     A combining run that finds no result there, or one that is not
c     of its calculation, makes the pass itself, so that a worker
c     that stopped while making it costs the run time and nothing
c     else.
c
c     Where the directory holds the file hspass-none no process makes
c     the pass, in a run with no fourth record or in a divided one:
c     each says so in one line and moves the stream past its draws,
c     so that MOBIL2 computes what it computes after the pass. Such a
c     run reports the trajectory method alone.
c
c     A run comes to HSDIV only if one of the two files is there
c     (HSASK); hspass-none goes before hspass-shared.
c     An exp-6 table has no such pass. This file is included by
c     mobcal_He.f; the nitrogen program has no MOBIL4.
c
      subroutine hsask(ihs)
c
c     What the run's directory says of the pass: ihs is 2 if no
c     process makes it, 1 if one process of a divided run makes it for
c     all, 0 if this process makes its own.
c
      implicit double precision (a-h,m-z)
      common/split/iwtot,iwme,inum,inor,iclaim
      ihs=2
      if(iwme.gt.0) open(19,file='../hspass-none',status='old',
     ?iostat=ios)
      if(iwme.eq.0) open(19,file='hspass-none',status='old',
     ?iostat=ios)
      if(ios.eq.0) close(19)
      if(ios.eq.0) return
      ihs=0
      if(iwtot.eq.0) return
      if(iwme.gt.0) open(19,file='../hspass-shared',status='old',
     ?iostat=ios)
      if(iwme.eq.0) open(19,file='hspass-shared',status='old',
     ?iostat=ios)
      if(ios.ne.0) return
      close(19)
      ihs=1
      return
      end
c
c     ***************************************************************
c
      subroutine hsdiv(ihs,t,ehsc,ehsm,pac,pam,imm)
c
c     The pass of coordinate set iic in a divided run, or in any run
c     that does not make it (ihs, from HSASK, is 2). ehsc, ehsm,
c     pac and pam are the main program's arrays over the sets. A
c     worker that leaves a pass to another sets ehsm(1) to zero, by
c     which the SUMMARY has no block for MOBIL4: a worker's cross
c     sections are never a result. So does every process of a run that
c     does not make the pass.
c
      implicit double precision (a-h,m-z)
      dimension ehsc(*),ehsm(*),pac(*),pam(*)
      character*20 fnclm
      include 'mobcal_arrays.inc'
      common/constants/mu,ro,eo,pi,cang,ro2,dipol,emax,m1,m2,
     ?xe,xk,xn,mconst,correct,romax,inatom,icoord,iic
      common/xrandom/i1,i2,i3,i4,i5,i6
      common/split/iwtot,iwme,inum,inor,iclaim
c
      if(ihs.eq.2) then
      write(8,701)
  701 format(//1x,'projection and hard-sphere pass (MOBIL4) not made')
      goto 10
      endif
      if(iwme.eq.0) then
      call hsget(t,ehsc(iic),ehsm(iic),pac(iic),pam(iic),imm,ios)
      if(ios.eq.0) goto 20
      call mobil4(t,inum,inor,ehsc(iic),ehsm(iic),pac(iic),pam(iic),
     ?imm)
      return
      endif
c     the create is exclusive, so exactly one worker makes the pass
      write(fnclm,'(a,i3.3,a)') '../hspass-',iic,'.clm'
      open(18,file=fnclm,status='new',iostat=ios)
      if(ios.eq.0) then
      write(18,'(i5)') iwme
      close(18)
      call mobil4(t,inum,inor,ehsc(iic),ehsm(iic),pac(iic),pam(iic),
     ?imm)
      call hsput(t,ehsc(iic),ehsm(iic),pac(iic),pam(iic),imm)
      return
      endif
      write(8,700)
  700 format(//1x,'projection and hard-sphere pass (MOBIL4) left to',
     ?' another process')
   10 ehsm(1)=0.d0
      imm=0
c     the draws of the pass, five per trajectory
   20 if(i5.eq.2) then
      call rngskip(5*inum)
      else
      do 30 i=1,5*inum
      rnb=xrand()
   30 continue
      endif
      return
      end
c
c     ***************************************************************
c
      subroutine hsput(t,ehscs,ehsmob,pacs,pamob,imm)
c
c     Leaves the result of the pass of set iic in the directory above
c     the worker's: a record of what the pass was made from and a
c     record of what it gave. The file is written under .tmp and
c     given its name when complete, tried six times a second apart,
c     as a chunk's is. A file that has the name already is left as it
c     is. With no file under the name the combining run makes the
c     pass.
c
      implicit double precision (a-h,m-z)
      character*20 fndat,fntmp
      logical lex
      common/constants/mu,ro,eo,pi,cang,ro2,dipol,emax,m1,m2,
     ?xe,xk,xn,mconst,correct,romax,inatom,icoord,iic
      common/xrandom/i1,i2,i3,i4,i5,i6
      common/split/iwtot,iwme,inum,inor,iclaim
      common/hsordr/crof(100)
c
      write(fndat,'(a,i3.3,a)') '../hspass-',iic,'.dat'
      write(fntmp,'(a,i3.3,a)') '../hspass-',iic,'.tmp'
      inquire(file=fndat,exist=lex)
      if(lex) return
      call hsion(f1,f2,f3,f4)
      open(19,file=fntmp,form='unformatted',iostat=ios)
      if(ios.ne.0) return
      write(19,iostat=ios) iic,inatom,i2,i5,inum,inor,t,mconst,
     ?f1,f2,f3,f4,iwme
      if(ios.eq.0) write(19,iostat=ios) imm,pacs,pamob,ehscs,ehsmob,
     ?crof
      close(19,iostat=ios2)
      if(ios.ne.0.or.ios2.ne.0) goto 20
      call rename(fntmp,fndat,ist)
      do 10 itry=1,5
      if(ist.eq.0) return
      call sleep(1)
      call rename(fntmp,fndat,ist)
   10 continue
      if(ist.eq.0) return
   20 open(19,file=fntmp,status='old',iostat=ios)
      if(ios.eq.0) close(19,status='delete',iostat=ios)
      return
      end
c
c     ***************************************************************
c
      subroutine hsget(t,ehscs,ehsmob,pacs,pamob,imm,ios)
c
c     The result of the pass of set iic, for the combining run. ios
c     is 0 if there is one, of this set, ion, seed, generator and
c     settings, and it is then printed as MOBIL4 prints it, in the
c     formats of MOBIL4; otherwise nothing is printed.
c
      implicit double precision (a-h,m-z)
      character*20 fndat
      logical lex
      common/printswitch/ip,it,iu1,iu2,iu3,iv,im2,im4,igs
      common/constants/mu,ro,eo,pi,cang,ro2,dipol,emax,m1,m2,
     ?xe,xk,xn,mconst,correct,romax,inatom,icoord,iic
      common/xrandom/i1,i2,i3,i4,i5,i6
      common/split/iwtot,iwme,inum,inor,iclaim
      common/hsordr/crof(100)
c
      ios=1
      write(fndat,'(a,i3.3,a)') 'hspass-',iic,'.dat'
      inquire(file=fndat,exist=lex)
      if(.not.lex) return
      open(19,file=fndat,form='unformatted',status='old',iostat=ios)
      if(ios.ne.0) return
      read(19,iostat=ios) jset,jatom,jseed,jgen,jinum,jinor,tpas,cpas,
     ?g1,g2,g3,g4,jw
      if(ios.eq.0) read(19,iostat=ios) jmm,pacs,pamob,ehscs,ehsmob,
     ?crof
      close(19)
      if(ios.ne.0) return
      call hsion(f1,f2,f3,f4)
      if(jset.ne.iic.or.jatom.ne.inatom.or.jseed.ne.i2.or.
     ?jgen.ne.i5.or.jinum.ne.inum.or.jinor.ne.inor.or.tpas.ne.t.or.
     ?cpas.ne.mconst.or.g1.ne.f1.or.g2.ne.f2.or.g3.ne.f3.or.
     ?g4.ne.f4) then
      ios=2
      return
      endif
      imm=jmm
c
      if(im4.eq.0) write(8,600)
  600 format(//1x,'mobility calculation by MOBIL4 (HS scattering)')
      if(im4.eq.0) write(8,601) inum,inor
  601 format(/1x,'number of Monte Carlo trajectories =',i7,
     ?/1x,'maximum number of reflections allowed =',i3)
      write(8,602) pamob,1.d0/pamob,pacs*1.d20
  602 format(/1x,'average PA mobility =',1pe11.4,
     ?/1x,'inverse average PA mobility =',e11.4,
     ?/1x,'average PA cross section =',e11.4)
      write(8,603) imm
  603 format(/1x,'maximum number of reflections encountered =',i3)
      if(im4.eq.0) then
      write(8,606)
  606 format(/5x,'order',3x,'cross section')
      do 2125 im=1,imm
 2125 write(8,604) im,crof(im)
  604 format(5x,i3,5x,1pe12.5)
      endif
      write(8,605) ehsmob,1.d0/ehsmob,ehscs*1.d20
  605 format(/1x,'average EHS mobility =',1pe11.4,
     ?/1x,'inverse average EHS mobility =',e11.4,
     ?/1x,'average EHS cross section =',e11.4)
      return
      end
c
c     ***************************************************************
c
      subroutine hsion(f1,f2,f3,f4)
c
c     Four sums by which HSGET knows the ion: its coordinates and
c     hard-sphere radii, each atom weighted by its place in the
c     input. The pass takes nothing else from the atoms.
c
      implicit double precision (a-h,m-z)
      include 'mobcal_arrays.inc'
      common/constants/mu,ro,eo,pi,cang,ro2,dipol,emax,m1,m2,
     ?xe,xk,xn,mconst,correct,romax,inatom,icoord,iic
c
      f1=0.d0
      f2=0.d0
      f3=0.d0
      f4=0.d0
      do 10 iatom=1,inatom
      f1=f1+dfloat(iatom)*ox(iatom)
      f2=f2+dfloat(iatom)*oy(iatom)
      f3=f3+dfloat(iatom)*oz(iatom)
      f4=f4+dfloat(iatom)*rhs(iatom)
   10 continue
      return
      end
