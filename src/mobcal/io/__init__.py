"""The file formats of the 2012 program: ``.mfj`` input, ``mobcal.in`` and the ``.out`` file;
and the ion file, ``X.ion.json``, from which a ``.mfj`` is written per run.

``mfj`` reads an input the way ``fcoord`` and ``ncoord`` do and refuses what they would stop on;
``ion`` reads, checks and writes the ion file and converts it to and from a ``.mfj``;
``mobcalmpi`` reads MobCal-MPI's nine-column ``.mfj``, an import source for an ion file, and
``tinker`` a Tinker ``.xyz`` with MMFF94 types, another; ``exp6`` gives each atom's mass and
MMFF94 parameters, from the ion file or by its types, and writes the 2018 nine-column ``.mfj``;
``smiles`` assigns an ion's MMFF94 types from a SMILES, with RDKit;
``infile`` writes the three-record run file; ``outfile`` normalizes an output for comparison
with the 2012 references and reads its SUMMARY block; ``result`` reads a run's result file,
``NAME.result.json``, back and writes its two inputs out again. Pure functions and data, no
Qt, and no subprocess but the ``git`` that names the commit an ion file records
(``mobcal.fortran._commit``).
"""
