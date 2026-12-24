c
c     ***************************************************************
c
c     The blocks of a divided run in chunks (fourth record of
c     mobcal.in, the word claim).
c
c     A block of MOBIL2 is the imp trajectories of one velocity point
c     of one cycle. Where the directory the processes share (the one
c     above a worker's, the combining run's own) holds the file
c     block-chunks, the claiming workers take each block in chunks of
c     the number of trajectories that file gives, the last chunk of a
c     block being whatever is left, so that a block is integrated by
c     as many workers as it has chunks. CHKWRK is a worker at one
c     block: it claims each chunk as a block is claimed, integrates
c     the chunks it wins with the statements of MOBIL2's loop over
c     im, and writes for each a file of every trajectory's 1-cos(X)
c     and sin(X)**2. CHKRD is the combining run at one block: it
c     reads the chunks in order and makes the block's two sums from
c     those values with the statements of that loop, in the order of
c     im, so that the sums are those of a block integrated whole.
c     A run with no fourth record does not come here, and a divided
c     run comes here only if block-chunks is there (CHKASK); a worker
c     with a fixed share takes whole blocks whether it is or not.
c
      subroutine chkask(ichk)
      implicit double precision (a-h,m-z)
      common/split/iwtot,iwme,inum,inor,iclaim
      ichk=0
      if(iwme.gt.0.and.iclaim.eq.0) return
      if(iwme.gt.0) open(19,file='../block-chunks',status='old',
     ?iostat=ios)
      if(iwme.eq.0) open(19,file='block-chunks',status='old',
     ?iostat=ios)
      if(ios.ne.0) return
      read(19,*,iostat=ios) ichk
      close(19)
      if(ios.ne.0.or.ichk.lt.1) then
      write(8,700)
  700 format(1x,'the file block-chunks does not hold a chunk size')
      close(8)
      stop 1
      endif
      return
      end
c
c     ***************************************************************
c
      subroutine chkwrk(ichk,imp,itn,inp,iic,ic,ig,kblk,kpos,v,bmx,
     ?ro,t,ang,jint)
c
c     Block kblk (cycle ic, point ig) of set iic in chunks of ichk
c     trajectories. kpos is the draw count at the block's first
c     trajectory (Philox), bmx is b2max(ig), and jint returns the
c     number of chunks integrated here. A chunk is claimed by the
c     exclusive create of ../claim-<set>-<block>-<chunk>. At Philox
c     the draw count is set to the first draw of a chunk won, 4 draws
c     per trajectory; at RANLUX the stream is drawn through a chunk
c     another worker has. The file of a chunk is written under .tmp
c     and given its name when complete, which is tried six times a
c     second apart, since another program can hold a new file for a
c     moment on Windows; a file that cannot be named stops the run
c     with status 1, as the combining run would want it. The file is
c     a first record of the set,
c     the cycle, the point, the seed, the generator, the settings,
c     the chunk size, the chunk's number, its first and last
c     trajectory and the worker; a record of 1-cos(X) and sin(X)**2
c     for each trajectory; and a last record of the trajectories that
c     did not conserve energy and the number of trajectories.
c
c     GSANG leaves the angle as it finds it when the first velocity
c     component of the gas atom ends at exactly zero, so that the
c     loop of MOBIL2 then uses the angle of the trajectory before.
c     Here the angle is set to 9.d9 before GSANG; a trajectory that
c     comes back with it is written with -1 for 1-cos(X), and CHKRD
c     repeats the values of the trajectory before it. The first
c     trajectory of a block is left as MOBIL2 has it.
c
      implicit double precision (a-h,m-z)
      integer*8 kpos
      character*32 fndat,fntmp,fnclm
      common/trajectory/sw1,sw2,dtsf1,dtsf2,cmin,ifail,ifailc,inwr
      common/xrandom/i1,i2,i3,i4,i5,i6
      common/split/iwtot,iwme,inum,inor,iclaim
c
      jint=0
      jch=0
      do 30 im0=1,imp,ichk
      jch=jch+1
      im1=min0(im0+ichk-1,imp)
      write(fnclm,'(a,i3.3,a,i5.5,a,i6.6)') '../claim-',iic,'-',kblk,
     ?'-',jch
      open(18,file=fnclm,status='new',iostat=ios)
      if(ios.ne.0) then
      if(i5.ne.2) then
      do 10 im=im0,im1
      rnb=xrand()
      call rantate
   10 continue
      endif
      goto 30
      endif
      write(18,'(i5)') iwme
      close(18)
      if(i5.eq.2) call rngseek(kpos+4*(im0-1))
      write(fndat,'(a,i3.3,a,i5.5,a,i6.6,a)') 'chunk-',iic,'-',kblk,
     ?'-',jch,'.dat'
      fntmp=fndat(1:22)//'.tmp'
      open(16,file=fntmp,form='unformatted')
      write(16) iic,ic,ig,i2,i5,imp,itn,inp,inum,inor,t,ichk,jch,
     ?im0,im1,iwme
      ifbeg=ifailc
      do 20 im=im0,im1
      rnb=xrand()
      call rantate
      bst2=rnb*bmx
      b=ro*dsqrt(bst2)
      a=ang
      if(im.gt.1) a=9.d9
      call gsang(v,b,erat,a,d1,istep)
      if(a.eq.9.d9) then
      hold1=-1.d0
      hold2=0.d0
      else
      ang=a
      hold1=1.d0-dcos(ang)
      hold2=dsin(ang)*dsin(ang)
      endif
      write(16) hold1,hold2
   20 continue
      write(16) ifailc-ifbeg,im1-im0+1
      close(16)
      call rename(fntmp,fndat,ist)
      do 25 itry=1,5
      if(ist.eq.0) goto 28
      call sleep(1)
      call rename(fntmp,fndat,ist)
   25 continue
   28 if(ist.ne.0) then
      write(8,701) fntmp(1:26),fndat(1:26)
  701 format(1x,'cannot rename ',a,' to ',a)
      close(8)
      stop 1
      endif
      jint=jint+1
   30 continue
      return
      end
c
c     ***************************************************************
c
      subroutine chkrd(ichk,imp,itn,inp,iic,ic,ig,kblk,bmx,t,temp1,
     ?temp2,ifblk,jrd)
c
c     The two sums of block kblk and the number of its trajectories
c     that did not conserve energy, from the files of its chunks in
c     the combining run's directory. Each file must be of this run's
c     seed, generator and settings and of the chunk its name says; a
c     chunk with no file, or with a file that is not so, stops the
c     run. jrd returns the number of chunks read.
c
      implicit double precision (a-h,m-z)
      character*32 fndat
      logical lex
      common/xrandom/i1,i2,i3,i4,i5,i6
      common/split/iwtot,iwme,inum,inor,iclaim
c
      temp1=0.d0
      temp2=0.d0
      hold1=0.d0
      hold2=0.d0
      ifblk=0
      jrd=0
      jch=0
      do 30 im0=1,imp,ichk
      jch=jch+1
      im1=min0(im0+ichk-1,imp)
      write(fndat,'(a,i3.3,a,i5.5,a,i6.6,a)') 'chunk-',iic,'-',kblk,
     ?'-',jch,'.dat'
      inquire(file=fndat,exist=lex)
      if(.not.lex) then
      write(8,701) fndat(1:26)
  701 format(/1x,'combining run: no file ',a,' for this chunk')
      close(8)
      stop 1
      endif
      open(16,file=fndat,form='unformatted',status='old',iostat=ios)
      if(ios.ne.0) goto 40
      read(16,iostat=ios) jset,jc,jg,jseed,jgen,jimp,jitn,jinp,jinum,
     ?jinor,tchk,jsz,jj,j0,j1,jw
      if(ios.ne.0) goto 40
      if(jset.ne.iic.or.jc.ne.ic.or.jg.ne.ig.or.jseed.ne.i2.or.
     ?jgen.ne.i5.or.jimp.ne.imp.or.jitn.ne.itn.or.jinp.ne.inp.or.
     ?jinum.ne.inum.or.jinor.ne.inor.or.tchk.ne.t.or.jsz.ne.ichk.or.
     ?jj.ne.jch.or.j0.ne.im0.or.j1.ne.im1) then
      write(8,703) fndat(1:26),jset,jc,jg,jseed,jgen,jimp,jitn,jinp,
     ?jinum,jinor,tchk,jsz,jj,j0,j1
  703 format(/1x,'file ',a,' is not this chunk: set',i4,' cycle',i3,
     ?' point',i3,' seed',i10,' generator',i2,' imp',i7,' itn',i4,
     ?' inp',i4,' inum',i8,' inor',i4,' t',1pe11.4,' size',i7,
     ?' chunk',i7,' from',i7,' to',i7)
      close(8)
      stop 1
      endif
      do 20 im=im0,im1
      read(16,iostat=ios) h1,h2
      if(ios.ne.0) goto 40
      if(h1.ne.-1.d0) then
      hold1=h1
      hold2=h2
      endif
      temp1=temp1+(hold1*bmx/dfloat(imp))
      temp2=temp2+(1.5d0*hold2*bmx/dfloat(imp))
   20 continue
      read(16,iostat=ios) jf,jn
      if(ios.ne.0.or.jn.ne.im1-im0+1) goto 40
      close(16)
      ifblk=ifblk+jf
      jrd=jrd+1
   30 continue
      return
   40 write(8,702) fndat(1:26)
  702 format(/1x,'file ',a,' cannot be read as a chunk file')
      close(8)
      stop 1
      end
