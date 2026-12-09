"""Topic keyword maps for sci-2025 trees (from syllabus-map/maths-sciences-cs.md S4-6).
Codes ONLY from that map. HL-only sets marked. Scoring: distinct keyword hits.
"""
import re

BIO = {
 "A1.1": ["water molecule","hydrogen bond","cohesion","adhesion","latent heat","specific heat capacity","solvent","hydrolysis","ice","water potential of pure"],
 "A1.2": ["nucleic acid","nucleotide","deoxyribose","ribose sugar","phosphodiester","double helix","base pairing","complementary base","pyrimidine","purine","DNA structure","RNA structure"],
 "A2.1": ["origin of life","origin of cells","miller","protocell","first cells","endosymbiosis","prebiotic"],
 "A2.2": ["cell structure","organelle structure","mitochondrion structure","chloroplast structure","rough endoplasmic","freeze-fracture","electron micrograph of a cell","cell ultrastructure"],
 "A2.3": ["virus","virion","capsid","bacteriophage","lytic cycle","lysogenic","retrovirus","viral"],
 "A3.1": ["biodiversity","diversity of species","species richness","genetic diversity","ecosystem diversity","quadrat","sampling method","mark-release-recapture","biodiversity index"],
 "A3.2": ["taxonomy","classification system","binomial","phylogenetic","cladogram","phylogeny","homologous structure","taxonomic"],
 "A4.1": ["evolution","speciation","fossil record","transitional fossil","common ancestor","natural selection acts","evolutionary"],
 "A4.2": ["conservation","endangered species","captive breeding","seed bank","habitat loss","protecting biodiversity","reintroduction"],
 "B1.1": ["carbohydrate","lipid","fatty acid","triglyceride","polysaccharide","glycerol","saturated fat","unsaturated fat","monosaccharide","starch","cellulose","glycogen","disaccharide"],
 "B1.2": ["amino acid","protein structure","primary structure","secondary structure","tertiary structure","quaternary structure","denaturation of protein","fibrous protein","globular protein","peptide bond"],
 "B2.1": ["plasma membrane","fluid mosaic","membrane phospholipid","facilitated diffusion","channel protein","carrier protein","membrane permeability","selectively permeable"],
 "B2.2": ["organelle","lysosome","peroxisome","golgi apparatus function","mitochondria function","chloroplast function","vesicle function","ribosome function in cells"],
 "B2.3": ["specialised cell","specialized cell","sperm cell","root hair cell","xylem vessel cell","red blood cell","adaptations of a cell","biconcave"],
 "B3.1": ["gas exchange","alveol","ventilation","spirometer","trachea","bronch","lung","breathing rate","tidal volume"],
 "B3.2": ["heart","cardiac","blood vessel","xylem","phloem","transpiration stream","transport in plants","blood circulation","artery","capillary","vein"],
 "B3.3": ["muscle contraction","sarcomere","actin","myosin","sliding filament","skeletal muscle","muscle fibre","neuromuscular"],
 "B4.1": ["adaptation to desert","desert plant","hydrophyte","xerophyte","animal adaptations","adapted to","cold climate animals"],
 "B4.2": ["niche","habitat niche","fundamental niche","realised niche"],
 "C1.1": ["enzyme","active site","substrate","enzyme inhibition","competitive inhibitor","non-competitive","denature","optimum ph for enzyme","enzyme catalysed","enzyme-catalysed"],
 "C1.2": ["cellular respiration","glycolysis","krebs cycle","oxidative phosphorylation","anaerobic respiration","aerobic respiration","lactate buildup","fermentation in cells","atp yield","electron transport chain"],
 "C1.3": ["photosynthesis","light-dependent reaction","calvin cycle","chlorophyll","photolysis","light intensity photosynthesis","carbon fixation","stroma","thylakoid"],
 "C2.1": ["hormone signalling","second messenger","g protein","receptor protein signalling","cell signalling","insulin signalling","cyclic amp","signal molecule binds"],
 "C2.2": ["neuron","action potential","synapse","resting potential","nerve impulse","axon","myelin","neurotransmitter","depolarisation","threshold potential"],
 "C3.1": ["digestive system","absorption in gut","villus","digestive enzyme","digestion of food","alimentary","small intestine absorption"],
 "C3.2": ["immune system","antibody","immune response","phagocyte","pathogen defence","innate immunity","adaptive immunity","white blood cell defence","antigen"],
 "C4.1": ["population growth","carrying capacity","exponential growth","logistic growth","population size","mark-recapture","limiting factor for population","population density"],
 "C4.2": ["energy flow","trophic level","biomass pyramid","carbon cycle","nitrogen cycle","eutrophication","food chain","food web","producer","consumer","decomposer","energy transfer in ecosystem"],
 "D1.1": ["DNA replication","semiconservative","helicase","DNA polymerase","replication fork","leading strand","lagging strand","proofreading"],
 "D1.2": ["protein synthesis","transcription","translation","messenger rna","mrna codon","trna anticodon","genetic code","ribosome translation","codon"],
 "D1.3": ["mutation","gene editing","crispr","substitution mutation","frameshift","silent mutation","missense","nonsense mutation","point mutation"],
 "D2.1": ["mitosis","meiosis","cell cycle","g1 phase","s phase","g2 phase","prophase","metaphase","chromosome number"],
 "D2.2": ["gene expression","lac operon","epigenetic","gene regulation","transcription factor","methylation of dna","operon","silencing a gene","gene switching"],
 "D2.3": ["water potential","solute potential","plasmolysis","turgor","plant cell osmosis","flaccid","water potential gradient"],
 "D3.1": ["reproduction","fertilisation","fertilization","gamete","sperm and egg","menstrual cycle","pollination","plant reproduction","sexual reproduction","zygote"],
 "D3.2": ["punnett","inheritance pattern","genotype","phenotype","dominant allele","recessive allele","test cross","probability of offspring","monohybrid","dihybrid"],
 "D3.3": ["homeostasis","thermoregulation","negative feedback","blood glucose regulation","osmoregulation","body temperature regulation","adh","hypothalamus regulation"],
 "D4.1": ["natural selection","directional selection","stabilising selection","disruptive selection","antibiotic resistance","selection pressure","fitness of organism","adaptation by selection"],
 "D4.2": ["ecosystem stability","climax community","ecological succession","stability of ecosystem","primary succession"],
 "D4.3": ["climate change","global warming","greenhouse gas emissions","rising sea level","climate ecosystem","carbon emissions climate"],
}
CHEM = {
 "S1.1": ["particulate","kinetic theory","states of matter particles","change of state","melting and boiling particles","particles in a solid"],
 "S1.2": ["proton number","number of protons","number of neutrons","mass number","atomic number","isotope","nucleus of an atom","subatomic","nuclide"],
 "S1.3": ["electron configuration","electron arrangement","orbital","subshell","principal energy level","4th main energy level","electron in an atom","shielding"],
 "S1.4": ["amount of substance","mole concept","molar mass","avogadro","empirical formula","molecular formula","per cent composition","percentage composition","relative formula mass"],
 "S1.5": ["ideal gas","gas equation","partial pressure","pressure exerted by a gas","volume of a gas sample","gas laws"],
 "S2.1": ["ionic bond","ionic compound","ionic lattice","ionic solid","electrostatic attraction ions","sodium chloride structure"],
 "S2.2": ["covalent bond","covalent molecule","molecular geometry","electron domain geometry","bond angle","single bond","double bond","triple bond","covalent network"],
 "S2.3": ["metallic bond","metallic structure","alloy","electrical conductivity of metals","delocalised electrons","metal lattice"],
 "S2.4": ["intermolecular force","van der waals","hydrogen bonding between molecules","dipole-dipole","boiling point of molecules","melting point trend molecules","london dispersion","material properties from bonding"],
 "S3.1": ["periodic table trend","periodic trend","atomic radius","ionisation energy","electronegativity trend","alkali metal","halogen","noble gas","transition element","group 1","group 17","period 3"],
 "S3.2": ["functional group","homologous series","infrared spectrum","mass spectrum","nmr","proton nmr","alkane","alkene","alcohol functional","ester","isomer","structural isomer","organic molecule","condensed formula"],
 "R1.1": ["enthalpy change","exothermic","endothermic","calorimetry","bond enthalpy","enthalpy of combustion","reaction enthalpy","delta h"],
 "R1.2": ["hess law","born-haber","enthalpy cycle","hess cycle","lattice enthalpy","formation enthalpy cycle"],
 "R1.3": ["fuel","fossil fuel","combustion of hydrogen fuel","energy density","biofuel","fuel cell fuel"],
 "R1.4": ["entropy","spontaneous reaction","delta s","entropy change","second law thermodynamics entropy"],
 "R2.1": ["stoichiometry","titration","concentration of solution","limiting reactant","percentage yield","purity of","amount of reactant","solution concentration","neutralisation calculation"],
 "R2.2": ["rate of reaction","reaction rate","activation energy","catalyst increases rate","collision theory","maxwell-boltzmann","rate equation","order of reaction","half-life kinetics","rate constant"],
 "R2.3": ["equilibrium","dynamic equilibrium","le chatelier","equilibrium constant","kc","kp","shift in equilibrium","equilibrium position"],
 "R3.1": ["proton transfer","brønsted","bronsted","acid and base","ph of","strong acid","weak acid","buffer solution","neutralisation proton","conjugate acid"],
 "R3.2": ["redox","oxidation number","oxidation state","electron transfer in reaction","electrochemical cell","voltaic cell","electrolytic cell","electrode potential","reducing agent","oxidising agent"],
 "R3.3": ["nucleophile","electrophile","electron pair sharing mechanism","electrophilic addition","nucleophilic substitution","free radical substitution","reaction mechanism arrow"],
 "R3.4": ["coordinate bond","dative covalent","coordinate covalent","lone pair donation","complex ion ligand","transition metal complex"],
}
# R3.4 note: syllabus map labels 3.3 electron sharing / 3.4 electron-pair sharing; keyword split above is heuristic, low margin -> low conf.

PHYS = {
 "A.1": ["kinematics","velocity time graph","displacement","acceleration","free fall","projectile","thrown horizontally","suvat","uniform acceleration","distance travelled","average velocity"],
 "A.2": ["force","newton","momentum","impulse","drag force","terminal velocity","friction force","resultant force","buoyancy force","tension in a string","collision momentum"],
 "A.3": ["work done","kinetic energy","gravitational potential energy","power","efficiency","energy density","work energy"],
 "A.4": ["rigid body","torque","moment of inertia","angular momentum","rotational","moment of a force","angular acceleration","centre of mass rotation"],
 "A.5": ["relativity","time dilation","length contraction","lorentz","spacetime","twin paradox","speed of light relativity","relativistic"],
 "B.1": ["thermal energy","internal energy","specific heat capacity","latent heat","temperature change","heat transferred","thermal capacity","phase change temperature"],
 "B.2": ["greenhouse effect","greenhouse gas","albedo","radiation balance","global warming","earth atmosphere radiation","solar constant planet"],
 "B.3": ["ideal gas","gas pressure","gas volume temperature","kinetic theory of gases","pressure of a gas","gas molecules collide","boyle","charles law"],
 "B.4": ["thermodynamics","first law of thermodynamics","adiabatic","isothermal process","pv diagram","thermodynamic cycle","entropy thermodynamics","work done by a gas"],
 "B.5": ["current","voltage","resistance","kirchhoff","ohm","electromotive force","emf","internal resistance","ammeter","voltmeter","circuit","power dissipated in a resistor","light-dependent resistor","cell of emf"],
 "C.1": ["simple harmonic motion","shm","restoring force","oscillation period shm","displacement shm","pendulum shm","spring oscillation"],
 "C.2": ["wavelength","wave speed","frequency of a wave","transverse wave","longitudinal wave","wavefront","sound wave properties","ripple tank wave"],
 "C.3": ["interference","diffraction","polarisation","polarization","double slit","diffraction grating","coherent waves","path difference"],
 "C.4": ["standing wave","stationary wave","nodes and antinodes","resonance in a tube","harmonic standing","stationary waves on a string"],
 "C.5": ["doppler effect","doppler shift","moving source observer waves","redshift doppler","observed wavelength moving"],
 "D.1": ["gravitational field","gravitational field strength","orbital speed","kepler","gravitational potential","escape velocity","orbit of a planet","weight on a planet"],
 "D.2": ["electric field","magnetic field","force on a charged particle","charged particle magnetic field","coulomb force","field lines","uniform magnetic field force"],
 "D.3": ["motion in fields","charged particle in an electric field","accelerated charge trajectory","velocity selector","cathode ray","particle deflects in field","electron gun"],
 "D.4": ["electromagnetic induction","faraday law","lenz law","induced emf","transformer","magnetic flux linkage","generator induction","changing magnetic flux"],
 "E.1": ["atomic model","rutherford","bohr model","energy levels atom","spectral lines","hydrogen atom energy","quantised energy levels"],
 "E.2": ["quantum","de broglie","photoelectric effect","wave-particle","uncertainty principle","photon momentum","photon energy","quantum behaviour"],
 "E.3": ["radioactive decay","half-life","decay constant","activity of a sample","alpha decay","beta decay","gamma emission decay","decay equation","counts per second decay"],
 "E.4": ["nuclear fission","fission reactor","chain reaction","critical mass","induced fission","uranium fission"],
 "E.5": ["nuclear fusion","stellar evolution","life cycle of a star","main sequence star","fusion in the sun","red giant star","star core fusion"],
}

_EXTRA = {
 "Biology": {
  "A1.1": ["water","hydrogen bonds","evaporation","ice"],
  "A1.2": ["nucleotides","nucleotide","antiparallel","base pairs","dna molecule","rna molecule"],
  "A2.1": ["first life","abiogenesis","prokaryotic cells evolved"],
  "A2.2": ["ultrastructure","membranous organelle","microscopy of cells","prokaryotic cell","eukaryotic cell","endoplasmic reticulum"],
  "A2.3": ["viruses","viral","host cell","infection cycle virus"],
  "A3.1": ["biodiversity","quadrats","transects","sampling","species abundance","simpson"],
  "A3.2": ["classification","binomial nomenclature","taxonomic","phylogenetic tree","evolutionary relationships"],
  "A4.1": ["evolution","speciation","fossils","extinct species evolved"],
  "A4.2": ["conservation","endangered","habitat destruction","rewilding","protect species"],
  "B1.1": ["carbohydrates","lipids","triglycerides","fatty acids","glucose","starch","cellulose","glycogen","oils and fats","saturated","unsaturated"],
  "B1.2": ["proteins","amino acids","polypeptide","protein folding","collagen","denatured proteins"],
  "B2.1": ["cell membrane","plasma membrane","phospholipid bilayer","macromolecules membrane","active transport","facilitated diffusion","membrane proteins"],
  "B2.2": ["functions of organelles","role of the mitochondrion","role of organelle","lysosomes","cytoskeleton organelle","secretion by cells vesicles"],
  "B2.3": ["specialised","specialized","sperm","palisade","root hair","epithelial cell","red blood cells"],
  "B3.1": ["alveoli","lungs","breathing","ventilation","gas exchange surface","bronchioles","surfactant","vital capacity"],
  "B3.2": ["heart","cardiac cycle","ventricle","atrium","blood vessels","transpiration","xylem","phloem translocation","translocation"],
  "B3.3": ["muscle","sarcomere","muscle contraction","actin and myosin","skeletal muscle"],
  "B4.1": ["adaptations","adapted","camouflage","desert adaptations","aquatic adaptations"],
  "B4.2": ["niche","habitat"],
  "C1.1": ["enzymes","enzyme","active site","substrate concentration","activation energy","catalysed","catalyzed"],
  "C1.2": ["respiration","aerobic","anaerobic","glycolysis","krebs","lactate","oxygen debt","glucose is broken down"],
  "C1.3": ["photosynthesis","photosynthetic","light intensity","carbon dioxide uptake","limiting factor","compensation point","oxygen evolved photosynthesis"],
  "C2.1": ["hormones","insulin","glucagon","adrenaline","second messenger","target cells hormone","cell signalling","signalling molecules"],
  "C2.2": ["neurons","neurones","action potential","synapse","nerve impulse","axon","dendrite","myelin","resting potential","sodium-potassium pump"],
  "C3.1": ["digestion","digestive","villi","villus","absorption","gut","alimentary canal","amylase","protease in digestion"],
  "C3.2": ["immune","antibodies","antibody","antigens","pathogens","phagocytosis","vaccination","lymphocytes"],
  "C4.1": ["population","carrying capacity","exponential growth","density-dependent","population growth","birth rate population"],
  "C4.2": ["trophic","food chain","food web","biomass","carbon cycle","nitrogen cycle","eutrophication","decomposers","producers","consumers"],
  "D1.1": ["dna replication","replication fork","dna polymerase","helicase","semiconservative","semi-conservative"],
  "D1.2": ["transcription","translation","mrna","trna","codon","anticodon","genetic code","protein synthesis"],
  "D1.3": ["mutations","mutation","crispr","gene editing","base substitution","frameshift","mutagen"],
  "D2.1": ["mitosis","meiosis","cell division","chromosomes","chromatids","cytokinesis","spindle"],
  "D2.2": ["gene expression","operon","epigenetic","transcription factors","methylation","gene regulation","gene silencing"],
  "D2.3": ["water potential","plasmolysis","turgid","flaccid","wilting","solute potential","osmosis in plant cells"],
  "D3.1": ["reproduction","fertilisation","fertilization","gametes","pollination","zygote","sexual reproduction"],
  "D3.2": ["genotype","phenotype","alleles","allele","homozygous","heterozygous","dominant","recessive","punnett","inheritance"],
  "D3.3": ["homeostasis","blood glucose","osmoregulation","thermoregulation","negative feedback","kidney homeostasis","body temperature"],
  "D4.1": ["natural selection","selection pressure","antibiotic resistance","directional selection","stabilising selection","disruptive selection"],
  "D4.2": ["succession","climax","ecosystem stability","pioneer species"],
  "D4.3": ["climate change","global warming","greenhouse gases","sea level rise","ocean acidification"],
 },
 "Chemistry": {
  "S1.1": ["particles","states of matter","arrangement of particles","kinetic energy of particles"],
  "S1.2": ["protons","neutrons","atomic number","mass number","isotopes","isotope","nucleons","nucleus","electrons in an atom count"],
  "S1.3": ["electron configurations","electron configuration","orbitals","subshells","energy levels","outer electrons","electron shells"],
  "S1.4": ["moles","mole","molar mass","avogadro","empirical formula","molecular formula","formula mass","percentage by mass"],
  "S1.5": ["ideal gas","partial pressures","pv = nrt","gas pressure","moles of gas"],
  "S2.1": ["ionic bonding","ionic compounds","ionic lattice","ions","ionic solids","electrostatic attractions between ions"],
  "S2.2": ["covalent bonding","covalent bonds","shared pair","bond angle","molecular geometry","electron domain geometry","trigonal pyramidal","tetrahedral molecule"],
  "S2.3": ["metallic bonding","metals","alloys","delocalised electrons","conductivity of metals"],
  "S2.4": ["intermolecular forces","van der waals","hydrogen bonding","dipole-dipole","london dispersion","attractions between molecules","boiling points of molecules"],
  "S3.1": ["periodic table","periods and groups","alkali metals","halogens","noble gases","transition metals","atomic radius","ionisation energy","electronegativity"],
  "S3.2": ["functional groups","alcohols","esters","alkenes","alkanes","carboxylic acids","amines","isomers","wavenumber","chemical shift","m/z","spectra identify organic","infrared","nmr spectroscopy","mass spectrometry"],
  "R1.1": ["enthalpy","exothermic","endothermic","calorimetry","bond enthalpies","bond enthalpy","heat energy change reaction"],
  "R1.2": ["hess law","born-haber","enthalpy cycles","lattice enthalpy","formation enthalpy"],
  "R1.3": ["fuels","fuel","fossil fuels","hydrogen fuel","combustion fuels"],
  "R1.4": ["entropy","spontaneous","disorder","entropy change"],
  "R2.1": ["titration","concentration","limiting reactant","limiting reagent","percentage yield","stoichiometric","moles of solution react"],
  "R2.2": ["rate of reaction","reaction rate","activation energy","catalyst","collision theory","rate equation","half-life","kinetics","maxwell-boltzmann"],
  "R2.3": ["equilibrium","equilibrium constant","le chatelier","kc","kp","reversible reaction equilibrium","dynamic equilibrium"],
  "R3.1": ["acids and bases","strong acid","weak acid","ph","conjugate acid-base pairs","buffer solutions","acid-base titration","proton donor","proton acceptor"],
  "R3.2": ["redox","oxidation","reduction","oxidation numbers","oxidation states","electrochemical cells","electrolysis","anode","cathode","voltaic","galvanic"],
  "R3.3": ["nucleophiles","electrophiles","nucleophilic","electrophilic","free radicals in reactions","curly arrows","reaction mechanisms organic"],
  "R3.4": ["coordinate bonds","dative covalent","coordinate covalent","ligands","complex ions","lone pair donation","transition metal complexes"],
 },
 "Physics": {
  "A.1": ["velocity","acceleration","displacement","projectile","projectiles","free fall","dropped","thrown","speed-time","velocity-time","uniformly accelerated","motion graph"],
  "A.2": ["resultant force","net force","momentum","impulse","drag","friction","tension","buoyancy","terminal velocity","collisions","newton's second","weight acting"],
  "A.3": ["work done","kinetic energy","gravitational potential energy","potential energy","energy density","power","efficiency","energy transferred"],
  "A.4": ["torque","rigid body","moment of inertia","angular momentum","angular velocity","rotational motion","moment of force"],
  "A.5": ["relativistic","time dilation","length contraction","lorentz factor","spacetime","twin paradox"],
  "B.1": ["thermal","internal energy","specific heat","latent heat","heat capacity","melting ice","phase change","heating curve"],
  "B.2": ["greenhouse","albedo","solar constant","radiation balance","intensity radiated","equilibrium temperature planet","warming atmosphere"],
  "B.3": ["ideal gas","gas pressure","pressure of the gas","gas temperature","molecules of a gas","internal energy of a gas","kelvin temperature gas"],
  "B.4": ["adiabatic","isothermal","thermodynamic","first law","p-v diagram","pv diagram","entropy change thermodynamics","heat engine cycle"],
  "B.5": ["potential difference","emf","electromotive force","internal resistance","ammeter","voltmeter","voltmeter reading","resistors","resistance of the wire","power dissipated","kirchhoff","light-dependent resistor","cell of emf","current in the circuit"],
  "C.1": ["simple harmonic","harmonic motion","shm","oscillations","oscillation","restoring force proportional","pendulum oscillations","spring-mass oscillation"],
  "C.2": ["wavelength","wave speed","transverse waves","longitudinal waves","frequency of the wave","sound waves","water waves","wavefronts"],
  "C.3": ["interference","diffraction","double-slit","diffraction grating","coherent sources","path difference","polarisation","polarization","diffraction pattern"],
  "C.4": ["standing waves","stationary waves","nodes","antinodes","resonant tube","harmonics of a string","standing wave pattern"],
  "C.5": ["doppler","doppler shift","observed frequency","redshift from moving","pitch of a siren moving"],
  "D.1": ["gravitational field","orbital velocity","escape velocity","kepler","satellite orbit","planet orbiting","gravitational potential","weight of an object gravitational"],
  "D.2": ["electric field","magnetic field","force on a charged particle","current-carrying wire magnetic force","coulomb's law","field strength","charged particles in fields force"],
  "D.3": ["velocity selector","electron deflection","charged particle trajectory","particle in an electric field","particle in a magnetic field moves","accelerated electrons deflect"],
  "D.4": ["electromagnetic induction","induced emf","induced pd","changing magnetic flux","transformer","lenz's law","faraday's law","generator induction"],
  "E.1": ["rutherford scattering","bohr","energy levels of the atom","spectral lines","emission spectra atoms","hydrogen atom","nucleus of the atom model","quantised orbits"],
  "E.2": ["photoelectric","photons","de broglie","wave-particle duality","uncertainty principle","photon energy","threshold frequency"],
  "E.3": ["radioactive decay","half-life","half life","decay constant","alpha decay","beta decay","gamma decay","activity of the sample","becquerel","radioactive isotope decay"],
  "E.4": ["nuclear fission","fission","chain reaction","critical mass","fission reactor","uranium nucleus splits","splitting of nuclei"],
  "E.5": ["nuclear fusion","fusion","main sequence","red giant","life of a star","stellar evolution","core of the sun fusion","white dwarf"],
 },
}
# merge extras into base maps
for _subj, _mp in _EXTRA.items():
    _base = {"Biology": BIO, "Chemistry": CHEM, "Physics": PHYS}[_subj]
    for _code, _kws in _mp.items():
        _base.setdefault(_code, []).extend([k for k in _kws if k not in _base.get(_code, [])])

HL_ONLY = {
 "Biology": {"A2.3","A3.2","B3.3","C2.1","D2.2"},
 "Chemistry": {"R1.4"},
 "Physics": {"A.4","A.5","B.4","D.4","E.2"},
}
MAPS = {"Biology": BIO, "Chemistry": CHEM, "Physics": PHYS}
COMMAND_TERMS = {"State","Calculate","Explain","Describe","Determine","Draw","Outline","Deduce","Suggest","Identify","List","Name","Give","Show","Prove","Compare","Contrast","Predict","Discuss","Evaluate","Justify","Comment","Sketch","Annotate","Label","Define","Distinguish","Deduce","Estimate","Measure","Plot","Graph","Devise","Design","Calculate","Determine","Explain","Suggest","Outline"}

def score_topics(subject, text):
    """Return sorted [(code, score)]: distinct keyword hits; multi-word phrases weigh 2, single words 1."""
    t = " " + text.lower().replace("\u2013", "-").replace("\u2014", "-") + " "
    out = []
    for code, kws in MAPS[subject].items():
        s = 0
        for kw in kws:
            if re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", t):
                s += 2 if (" " in kw or "-" in kw) else 1
        if s:
            out.append((code, s))
    out.sort(key=lambda x: (-x[1], x[0]))
    return out

def tag(subject, level, text):
    scored = score_topics(subject, text)
    if not scored:
        return [], "low", scored
    top_code, top = scored[0]
    second = scored[1][1] if len(scored) > 1 else 0
    # confidence heuristic (weighted scores: phrases=2, words=1)
    if top >= 4 and top - second >= 2:
        conf = "high"
    elif top >= 2 and top > second:
        conf = "med"
    else:
        conf = "low"
    if level == "SL" and top_code in HL_ONLY.get(subject, set()):
        conf = "low"
    return [top_code], conf, scored
