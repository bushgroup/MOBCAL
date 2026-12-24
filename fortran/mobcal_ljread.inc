c
c     ***************************************************************
c
c     The element table. Until 2026 each program assigned every atom
c     its mass, Lennard-Jones well depth and radius and hard-sphere
c     radius from a chain of if(imass(iatom).eq.NN) blocks in FCOORD
c     and again in NCOORD. The table is now read once, by LJREAD, from
c     the file parameters.tab in the working directory, which the
c     mobcal package renders from its data file for the gas before
c     every run; FCOORD and NCOORD look each atom up with LJPARM. The
c     numbers are the 2012 numbers: every token is converted by the
c     kind the 2012 source gave it, and each quantity is evaluated
c     term for term as the 2012 statement evaluated it.
c
c     Since 2026-12 the same file may instead be an exp-6 table, the
c     constants of the MMFF94/exp-6 programs of 2017 and 2018: its
c     first line says which it is, and LJREAD sets ipot from it, 1 for
c     an element table and the 12-6 potential of 2012, 2 for an exp-6
c     table. Nothing an element table gives a 2012 calculation is
c     read or evaluated differently for that.
c
c     This file is included by mobcal_He.f and mobcal_N2.f.
c
c     ***************************************************************
c
      subroutine ljread(gas)
c
c     Reads parameters.tab. Its lines: a header naming the format
c     (MOBCAL-LJ 1), the gas, the set and the hash of the file it was
c     rendered from; the kind in bytes, 4 or 8, of the mass, well
c     depth, radius and hard-sphere columns; in nitrogen the four
c     combining constants eogas, rogas, conve, convr; the number of
c     rows; and one row per element, its integer mass key and four
c     tokens. Each token is read as text and converted by its column's
c     kind, so that a literal the 2012 source spelled in single
c     precision gives the number the compiled source gave. The set's
c     name and hash are printed to the screen; the output file gains
c     no line. A table that is missing, not of this format, for the
c     other gas, or longer than ltab rows is refused with status 1.
c
c     An exp-6 table has the header MOBCAL-EXP6 1 with the same gas,
c     set and hash, and no element rows: four lines of tokens follow,
c     the MMFF94 constants of the gas (alpha, N, A, G), the constants
c     of the MMFF94 combining rules (B, beta, the prefactor of the
c     well depth, joules per kcal), the constants of the exp-6 term of
c     MM3 (the prefactors of the repulsion and the dispersion with the
c     exponent between them, and the factor the well depth is divided
c     by), and the two scale factors, distance and energy. Every token
c     is the literal the 2017 or 2018 source spelled, or the factor
c     its command line carried, read as text and converted to double
c     precision, the kind those programs gave every one of them. They
c     go to the common block exp6, and the table is left with no row.
c
      implicit double precision (a-h,m-z)
      character*2 gas
      parameter (ltab=100)
      common/ljtable/xmtab(ltab),eptab(ltab),rotab(ltab),rhtab(ltab),
     ?itab,ktab(ltab)
      common/exp6/e6alph,e6n,e6a,e6g,e6b,e6beta,e6pre,e6kcal,
     ?e6rep,e6exp,e6dis,e6well,distsca,enersca,ipot
      character*16 magic
      character*2 tgas
      character*60 tname
      character*64 thash
      character*32 tok(4)
      dimension ikind(4),val(4),e6(14)
      real s4
c
      open(21,file='parameters.tab',status='old',iostat=ios)
      if(ios.ne.0) then
      write(8,601)
      write(6,601)
  601 format(1x,'parameter table parameters.tab not found in the ',
     ?'working directory; mobcal run writes it')
      close (8)
      stop 1
      endif
c
      read(21,*,iostat=ios) magic,ifmt,tgas,tname,thash
      ipot=0
      if(ios.eq.0.and.ifmt.eq.1) then
      if(magic.eq.'MOBCAL-LJ') ipot=1
      if(magic.eq.'MOBCAL-EXP6') ipot=2
      endif
      if(ipot.eq.0) then
      write(8,602)
      write(6,602)
  602 format(1x,'parameters.tab is not a MOBCAL-LJ 1 or ',
     ?'MOBCAL-EXP6 1 table')
      close (8)
      stop 1
      endif
      if(tgas.ne.gas) then
      write(8,603) tgas,gas
      write(6,603) tgas,gas
  603 format(1x,'parameters.tab is a table for ',a2,
     ?'; this program is for ',a2)
      close (8)
      stop 1
      endif
c
c     an exp-6 table: four lines of 4, 4, 4 and 2 tokens, each read as
c     text and converted to double precision
c
      if(ipot.eq.2) then
      ie=0
      do 45 il=1,4
      jt=4
      if(il.eq.4) jt=2
      read(21,*,iostat=ios) (tok(j),j=1,jt)
      if(ios.ne.0) goto 91
      do 40 j=1,jt
      ie=ie+1
      read(tok(j),*,iostat=ios) e6(ie)
      if(ios.ne.0) goto 91
   40 continue
   45 continue
      close (21)
      e6alph=e6(1)
      e6n=e6(2)
      e6a=e6(3)
      e6g=e6(4)
      e6b=e6(5)
      e6beta=e6(6)
      e6pre=e6(7)
      e6kcal=e6(8)
      e6rep=e6(9)
      e6exp=e6(10)
      e6dis=e6(11)
      e6well=e6(12)
      distsca=e6(13)
      enersca=e6(14)
      itab=0
      l=60
      goto 30
      endif
c
      read(21,*,iostat=ios) (ikind(j),j=1,4)
      if(ios.ne.0) goto 90
      do 10 j=1,4
      if(ikind(j).ne.4.and.ikind(j).ne.8) then
      write(8,604) ikind(j)
      write(6,604) ikind(j)
  604 format(1x,'parameters.tab declares a kind of',i4,
     ?' bytes; 4 or 8 are read')
      close (8)
      stop 1
      endif
   10 continue
c
c     nitrogen: the combining constants, double precision, as the
c     2012 source assigned them before each chain
c
      if(gas.eq.'N2') then
      read(21,*,iostat=ios) (tok(j),j=1,4)
      if(ios.ne.0) goto 90
      read(tok(1),*,iostat=ios) eogas
      if(ios.ne.0) goto 90
      read(tok(2),*,iostat=ios) rogas
      if(ios.ne.0) goto 90
      read(tok(3),*,iostat=ios) conve
      if(ios.ne.0) goto 90
      read(tok(4),*,iostat=ios) convr
      if(ios.ne.0) goto 90
      endif
c
      read(21,*,iostat=ios) itab
      if(ios.ne.0) goto 90
      if(itab.lt.1.or.itab.gt.ltab) then
      write(8,605) itab,ltab
      write(6,605) itab,ltab
  605 format(1x,'parameters.tab has',i6,' rows; 1 to',i4,
     ?' are allowed')
      close (8)
      stop 1
      endif
c
c     each row: the key, then the four tokens converted by kind and
c     promoted; the well depth and radius evaluated as the 2012
c     statements did, up to the factor xe or 1.0d-10 that LJPARM
c     applies per atom
c
      do 20 i=1,itab
      read(21,*,iostat=ios) ktab(i),(tok(j),j=1,4)
      if(ios.ne.0) goto 90
      do 15 j=1,4
      if(ikind(j).eq.4) then
      read(tok(j),*,iostat=ios) s4
      val(j)=dble(s4)
      else
      read(tok(j),*,iostat=ios) val(j)
      endif
      if(ios.ne.0) goto 90
   15 continue
      xmtab(i)=val(1)
      if(gas.eq.'N2') then
      eptab(i)=dsqrt(eogas*val(2))*conve
      rotab(i)=dsqrt(rogas*val(3))*convr
      else
      eptab(i)=val(2)
      rotab(i)=val(3)
      endif
      rhtab(i)=val(4)
   20 continue
      close (21)
c
      l=60
   30 if(tname(l:l).eq.' '.and.l.gt.1) then
      l=l-1
      goto 30
      endif
      write(6,606) tname(1:l),thash
  606 format(1x,'parameter set ',a,1x,a64)
      return
c
   90 write(8,607)
      write(6,607)
  607 format(1x,'parameters.tab cannot be read as a MOBCAL-LJ 1 ',
     ?'table')
      close (8)
      stop 1
c
   91 write(8,608)
      write(6,608)
  608 format(1x,'parameters.tab cannot be read as a MOBCAL-EXP6 1 ',
     ?'table')
      close (8)
      stop 1
      end
c
c     ***************************************************************
c
      subroutine ljparm(key,xe,itest,xm,e,r,rh)
c
c     Looks one atom's integer mass key up in the table LJREAD read
c     and assigns its mass, well depth, radius and hard-sphere radius
c     as the 2012 statements did: the well depth times xe, the two
c     radii times 1.0d-10. itest is 1 when the key is in the table and
c     0 when it is not, which the caller refuses with its format 602.
c
      implicit double precision (a-h,m-z)
      parameter (ltab=100)
      common/ljtable/xmtab(ltab),eptab(ltab),rotab(ltab),rhtab(ltab),
     ?itab,ktab(ltab)
c
      itest=0
      do 10 i=1,itab
      if(ktab(i).eq.key) then
      itest=1
      xm=xmtab(i)
      e=eptab(i)*xe
      r=rotab(i)*1.0d-10
      rh=rhtab(i)*1.0d-10
      endif
   10 continue
      return
      end
c
c     ***************************************************************
c
      subroutine exp6parm(alpha,en,a,g,xn,e,r)
c
c     Combines one atom's MMFF94 constants, as its line of the input
c     gives them (alpha, N, A, G), with those of the gas in the exp-6
c     table LJREAD read, by the MMFF94 rules as the programs of 2017
c     and 2018 wrote them in FCOORD and NCOORD, statement for
c     statement and in their order: the minimum-energy separation of
c     the like pair of each, A*alpha**(1/4); that of the unlike pair
c     from their mean and the factor in B and beta; the well depth in
c     kcal/mol from the Slater-Kirkwood expression. The separation is
c     then scaled by the distance factor and taken to metres, the well
c     depth scaled by the energy factor, taken to joules per pair
c     with xn, the program's Avogadro constant, and divided by the
c     well depth of the MM3 exp-6 term in units of its own epsilon,
c     so that the term DLJPOT evaluates has the well depth of the
c     MMFF94 pair. r returns the separation and e the well depth,
c     which the callers keep in rolj and eolj, the slots an element
c     table fills; romax is then the same statement for either table.
c
      implicit double precision (a-h,m-z)
      common/exp6/e6alph,e6n,e6a,e6g,e6b,e6beta,e6pre,e6kcal,
     ?e6rep,e6exp,e6dis,e6well,distsca,enersca,ipot
c
      rgstar=e6a*(e6alph**(0.25d0))
      riistar=a*(alpha**0.25d0)
      rsum=riistar+rgstar
      gammaij=(riistar-rgstar)/rsum
      coeff1=-e6beta*gammaij*gammaij
      r=0.5d0*rsum*(1.0d0+e6b*(1-exp(coeff1)))
c
      coeff2=e6pre*g*e6g*alpha*e6alph
      coeff3=sqrt(alpha/en)+sqrt(e6alph/e6n)
      e=coeff2/(coeff3*(r**6.d0))
c
      r=r*1.0d-10*distsca
      e=e*e6kcal/xn*enersca
      e=e/e6well
      return
      end
c
c     ***************************************************************
c
      subroutine exp6line(iatom)
c
c     Refuses an atom line that does not carry the nine numbers an
c     exp-6 table needs, before FCOORD or NCOORD reads it. The line of
c     a 2012 input carries four or five, and the list-directed read of
c     nine would go on into the lines that follow and take coordinates
c     for alpha, N, A and G. The line is read as text, nine numbers
c     are read from the text, and the file is put back one record, so
c     that the caller's read takes the same line and is the statement
c     it would be without this routine. A line that ends before the
c     ninth number, holds something that is not a number among the
c     nine, or is not there at all stops the run with status 1.
c
      implicit double precision (a-h,m-z)
      character*1024 line
      dimension v(9)
c
      read(9,'(a)',end=10) line
      read(line,*,iostat=ios) (v(i),i=1,9)
      if(ios.ne.0) goto 10
      backspace 9
      return
c
   10 write(8,609) iatom
      write(6,609) iatom
  609 format(1x,'atom line',i7,' does not carry the nine numbers',
     ?' an exp-6 table needs',/1x,'(x, y, z, mass, charge, alpha, N,',
     ?' A, G)')
      close (8)
      stop 1
      end
c
c     ***************************************************************
c
      subroutine ljline(iatom)
c
c     Refuses an atom line that carries nine numbers under a 12-6
c     table, before FCOORD or NCOORD reads it. Such a line is that of
c     an exp-6 input: the read of four or five numbers would take its
c     coordinates, mass and charge and leave alpha, N, A and G unread
c     without a word. The line is read as text, nine numbers are read
c     from the text, and the file is put back one record, so that the
c     caller's read takes the same line and is the statement it would
c     be without this routine. A line of more than nine fields, set
c     apart by blanks, tabs or commas, is not that of an exp-6 input
c     and is read as in 2012, its fields after the fifth unread, as
c     mobcal.io.mfj has it. V starts at a value no input holds, so
c     a line the list-directed read ends early on, at a slash or a
c     null value, does not count as nine. At the end of the file the
c     file is put back too, and the caller's read meets the end.
c
      implicit double precision (a-h,m-z)
      character*1024 line
      dimension v(9)
c
      ios=-1
      read(9,'(a)',end=10) line
      do 20 i=1,9
   20 v(i)=-1.d300
      read(line,*,iostat=ios) (v(i),i=1,9)
   10 backspace 9
      if(ios.ne.0) return
      nf=0
      ifld=0
      do 25 i=1,1024
      if(line(i:i).eq.' '.or.line(i:i).eq.','.or.
     ?line(i:i).eq.char(9).or.line(i:i).eq.char(13)) then
      ifld=0
      else
      if(ifld.eq.0) nf=nf+1
      ifld=1
      endif
   25 continue
      if(nf.ne.9) return
      do 30 i=1,9
      if(v(i).eq.-1.d300) return
   30 continue
c
      write(8,610) iatom
      write(6,610) iatom
  610 format(1x,'atom line',i7,' carries nine numbers (x, y, z, mass,',
     ?' charge, alpha,',/1x,'N, A, G), which an exp-6 table reads and',
     ?' this 12-6 table does not')
      close (8)
      stop 1
      end
