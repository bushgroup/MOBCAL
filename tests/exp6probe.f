      program exp6probe
c
c     The fourteen numbers of an exp-6 table at full precision, through
c     the program's own reader. Compiled with mobcal_ljread.inc from
c     the fortran directory (gfortran -I), run where a parameters.tab
c     is, with the gas (He or N2) on standard input. Writes ipot and
c     the number of element rows, then the fourteen in the order of
c     the table as 64-bit patterns. A refusal goes to probe.txt and
c     the screen, status 1.
c
      implicit double precision (a-h,m-z)
      character*2 gas
      parameter (ltab=100)
      common/ljtable/xmtab(ltab),eptab(ltab),rotab(ltab),rhtab(ltab),
     ?itab,ktab(ltab)
      common/exp6/e6alph,e6n,e6a,e6g,e6b,e6beta,e6pre,e6kcal,
     ?e6rep,e6exp,e6dis,e6well,distsca,enersca,ipot
c
      read(5,'(a2)') gas
      open(8,file='probe.txt')
      call ljread(gas)
      write(8,600) ipot,itab
  600 format(i1,1x,i4)
      if(ipot.eq.2) write(8,601) e6alph,e6n,e6a,e6g,e6b,e6beta,e6pre,
     ?e6kcal,e6rep,e6exp,e6dis,e6well,distsca,enersca
  601 format(z16.16)
      close (8)
      stop
      end
c
      include 'mobcal_ljread.inc'
