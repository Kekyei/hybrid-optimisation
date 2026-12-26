// Live in-browser port of the Python hybrid_optimisation package.
// One physical model, three formulations: LP (binaries relaxed), MILP
// (integer commitment, linear curves), MINLP (curved part-load efficiency,
// start costs, min up/down times). Cluster obligations are report-anchored:
// Ascenty firm 110 MW, Zeeland 30 kt/yr H2, Rio Cullen site demand + gas
// backup, Brzezinka solar+battery one connection, Centre Manche PPA export.
// Synthetic profiles/prices; screening model, not OptimHYSe.

export const HOURS = 288;
export const WEIGHT = 8760.0 / HOURS;

export const CLUSTERS = {
  brzezinka: {name:"Brzezinka, Poland — solar + BESS + wind under study, one grid connection [Report p.31]",
    pv:303, wind:0, bess_mw:106, bess_mwh:212, gas:0, electrolyser:0,
    max_pv:350, max_wind:245, max_bess_mw:220, max_bess_mwh:880, max_gas:100, max_electrolyser:0,
    grid_cap:250, firm_block:0, price:72, min_pv:303, solar_scale:0.75, wind_scale:0.85, seed:11},
  ascenty: {name:"Casa dos Ventos / Ascenty, Brazil — 110 MW firm 24/7 from 0.3 GW PV+wind [Report p.25]",
    pv:150, wind:150, bess_mw:55, bess_mwh:220, gas:0, electrolyser:0,
    max_pv:400, max_wind:400, max_bess_mw:160, max_bess_mwh:960, max_gas:0, max_electrolyser:0,
    grid_cap:120, ppa_price:65, firm_block:110, price:58, solar_scale:1.40, wind_scale:1.20, seed:23},
  zeeland: {name:"Zeeland + OranjeWind, Netherlands — 795 MW OranjeWind + 250 MW electrolyser, up to 30 kt H2/yr [Report p.54]",
    pv:0, wind:795, bess_mw:50, bess_mwh:200, gas:0, electrolyser:250,
    max_pv:200, max_wind:795, capex_excluded:["wind"], power_transfer_price:65, max_bess_mw:200, max_bess_mwh:800, max_gas:0, max_electrolyser:400,
    grid_cap:300, firm_block:0, price:78, min_wind:795, min_electrolyser:250, wind_capex_m:2.80, solar_scale:0.80, wind_scale:1.15, seed:37},
  rio_cullen: {name:"Rio Cullen / Canandon Alfa, Argentina — 8.4 MW wind + 9.2 MWh battery hybrid [Report p.50]",
    pv:0, wind:8.4, bess_mw:4.6, bess_mwh:9.2, gas:6, electrolyser:0,
    max_pv:20, max_wind:30, max_bess_mw:15, max_bess_mwh:60, max_gas:15, max_electrolyser:0,
    grid_cap:10, firm_block:6, price:65, min_wind:8.4, ppa_price:70, solar_scale:0.95, wind_scale:1.35, seed:41},
  centre_manche: {name:"Centre Manche 2, France — 1.5 GW offshore wind, FID 2029 [Report pp.30,34]",
    pv:0, wind:1500, bess_mw:0, bess_mwh:0, gas:0, electrolyser:0,
    max_pv:0, max_wind:1500, min_wind:1500, wind_capex_m:3.00, ppa_price:75, max_bess_mw:400, max_bess_mwh:1600, max_gas:0, max_electrolyser:300,
    grid_cap:1500, firm_block:0, price:70, solar_scale:0.80, wind_scale:1.45, seed:53},
};

export const MODELS = {
  sizing:"1 · Design & sizing — optimal capacities for investment decisions",
  dispatch:"2 · Operational dispatch — MILP hourly operation, fixed design",
  investment:"3 · Techno-economics — project/equity NPV, IRR, LCOE, DSCR",
  battery_stacking:"4 · Battery revenue stacking — arbitrage + ancillary reserve",
  ppa_portfolio:"5 · Portfolio & PPA valuation — capture price, firmness, shortfall",
  ems_performance:"6 · EMS performance — forecast vs actual KPI deviations",
};

export const SCENARIOS = {
  base:{name:"Base case", price:1.0, capex:1.0, resource:1.0, fuel_carbon:1.0, ancillary:1.0},
  high_price:{name:"High power prices (+30%)", price:1.30, capex:1.0, resource:1.0, fuel_carbon:1.15, ancillary:1.2},
  cannibalisation:{name:"Capture-price cannibalisation (-35% merchant)", price:0.65, capex:1.0, resource:1.05, fuel_carbon:1.0, ancillary:0.9},
  capex_inflation:{name:"Capex inflation (+25%)", price:1.0, capex:1.25, resource:1.0, fuel_carbon:1.0, ancillary:1.0},
  low_resource:{name:"Low resource year (-15% wind/solar)", price:1.08, capex:1.0, resource:0.85, fuel_carbon:1.0, ancillary:1.0},
  fuel_carbon_stress:{name:"Fuel + carbon stress (x1.8)", price:1.12, capex:1.05, resource:1.0, fuel_carbon:1.8, ancillary:1.1},
};

export const DEFAULTS = {
  capex_pv_m:0.75, capex_wind_m:1.40, capex_bess_mw_m:0.12, capex_bess_mwh_m:0.28,
  capex_gas_m:0.90, capex_electrolyser_m:2.40, opex_pct:2.2, wacc:7.0, life:25,
  tax:25.0, ppa_price:85.0, ppa_share:70.0, h2_price:5.0, ancillary_price:9.0,
  gas_cost:58.0, carbon_cost:28.0, gearing:65.0, debt_rate:5.0, debt_tenor:15,
  unserved_penalty:300.0, bess_rte:88.0,
  // Zeeland dispatch (report: up to 30 kt H2/yr from 250 MW electrolyser)
  h2_target_kt:30.0, h2_storage_t:200.0, elec_min_load_pct:15.0,
  elec_ramp_mw_h:100.0, elec_sec_kwh_kg:50.0, h2_shortfall_penalty:10.0,
  bess_degradation:4.0,
  elec_start_cost:2000.0, elec_min_up_h:4.0, elec_min_down_h:2.0,
  elec_degradation:2.0,
  firm_demand_mw:0.0, // 0 = cluster report value, shown in UI
  gas_min_load_pct:35.0, gas_ramp_pct_h:50.0, gas_start_cost:500.0,
  gas_min_up_h:2.0, gas_min_down_h:1.0,
};
// Parameter values the UI shows when a cluster is selected.
export const CLUSTER_PARAM_DEFAULTS={
  ascenty:{firm_demand_mw:110,ppa_price:65},
  rio_cullen:{firm_demand_mw:6,ppa_price:70},
  centre_manche:{ppa_price:75},
};
export const CAPEX_KEYS = ["capex_pv_m","capex_wind_m","capex_bess_mw_m","capex_bess_mwh_m",
  "capex_gas_m","capex_electrolyser_m"];
export const CAP = ["pv","wind","bess_mw","bess_mwh","gas","electrolyser"];
// Editable Design MW group shown at the top of Parameters. Defaults are the
// selected cluster's report design; the user can change every value, so no
// capacity or grid limit is hidden in the backend. Semantics: in Sizing
// these values are caps (the optimiser may build up to them, floor 0, and
// 0 excludes a technology); in every other hypothesis they are the exact
// fixed design. Grid cap is the exact export limit in all hypotheses.
// Report-committed capacities (min_* in CLUSTERS, shown as ">=" floors in
// the UI) remain floors in Sizing, capped by the edited value: editing
// Solar to 200 makes the floor 200, editing to 0 excludes it.
export const DESIGN_FIELDS = [
  ["pv","Solar","MW"],["wind","Wind","MW"],
  ["bess_mw","Battery","MW"],["bess_mwh","Battery energy","MWh"],
  ["gas","Gas","MW"],["electrolyser","Electrolyser","MW"],
  ["grid_cap","Grid cap","MW"],
];
export function reportDesign(clusterKey="brzezinka") {
  const cl=CLUSTERS[clusterKey];
  return Object.fromEntries(DESIGN_FIELDS.map(([k])=>[k,cl[k]]));
}
function designOverrides(clusterKey, inputs) {
  const raw=inputs&&inputs.design_mw;
  if (!raw||typeof raw!=="object") return null;
  const design=reportDesign(clusterKey);
  for (const [k] of DESIGN_FIELDS) {
    const v=Number(raw[k]);
    if (Number.isFinite(v)) design[k]=Math.max(0,v);
  }
  return design;
}

export const ALGORITHMS = {
  lp:"LP — linear relaxation, fractional commitment, optimistic bound",
  milp:"MILP — integer commitment, linear equipment curves, proven optimal for the linear model",
  minlp:"MINLP — nonlinear part-load efficiency curves, start costs, min up/down times",
};
export const ALGORITHM_NOTES = {
  lp:"Units can run at fractional commitment. Quickest solve; an optimistic bound no real plant can beat.",
  milp:"Straight-line equipment curves; on/off and battery charge/discharge are integer. Proven optimal for the simplified linear model.",
  minlp:"Curved physics: electrolyser kg/MWh peaks near 60% load, gas fuel cost rises at part load; start costs and min up/down times apply.",
};

// ---- parameters.py ----
export const PARAMETERS = {
  capex_pv_m:["PV capex","€m/MW","Capex"],
  capex_wind_m:["Wind capex","€m/MW","Capex"],
  capex_bess_mw_m:["BESS capex MW","€m/MW","Capex"],
  capex_bess_mwh_m:["BESS capex MWh","€m/MWh","Capex"],
  capex_gas_m:["Gas capex","€m/MW","Capex"],
  capex_electrolyser_m:["Electrolyser capex","€m/MW","Capex"],
  opex_pct:["Opex","%/yr","Finance"],
  wacc:["WACC","%","Finance"],
  life:["Life","years","Finance"],
  tax:["Tax","%","Finance"],
  gearing:["Gearing","%","Finance"],
  debt_rate:["Debt rate","%","Finance"],
  debt_tenor:["Debt tenor","years","Finance"],
  ppa_price:["PPA price","€/MWh","Market"],
  ppa_share:["PPA share","%","Market"],
  h2_price:["H2 price","€/kg","Market"],
  ancillary_price:["Ancillary price","€/MW/h","Market"],
  gas_cost:["Gas cost","€/MWh","Market"],
  carbon_cost:["Carbon cost","€/MWh","Market"],
  unserved_penalty:["Unserved penalty","€/MWh","Plant"],
  bess_rte:["Battery RTE","%","Plant"],
  h2_target_kt:["H2 supply target","kt/yr","Hydrogen"],
  h2_storage_t:["H2 storage","t","Hydrogen"],
  elec_min_load_pct:["Electrolyser min load","%","Hydrogen"],
  elec_ramp_mw_h:["Electrolyser ramp","MW/h","Hydrogen"],
  elec_sec_kwh_kg:["Electrolyser consumption","kWh/kg","Hydrogen"],
  h2_shortfall_penalty:["H2 shortfall penalty","€/kg","Hydrogen"],
  bess_degradation:["Battery degradation","€/MWh","Plant"],
  elec_start_cost:["Electrolyser start cost","€/start","Hydrogen"],
  elec_min_up_h:["Electrolyser min up time","h","Hydrogen"],
  elec_min_down_h:["Electrolyser min down time","h","Hydrogen"],
  elec_degradation:["Electrolyser degradation","€/MWh","Hydrogen"],
  firm_demand_mw:["Firm demand","MW","Demand"],
  gas_min_load_pct:["Gas min load","%","Gas"],
  gas_ramp_pct_h:["Gas ramp","%/h","Gas"],
  gas_start_cost:["Gas start cost","€/start","Gas"],
  gas_min_up_h:["Gas min up time","h","Gas"],
  gas_min_down_h:["Gas min down time","h","Gas"],
};

export function relevantParameters(model="sizing", clusterKey="brzezinka", design=null) {
  const cl = CLUSTERS[clusterKey];
  const can = {}, has = {};
  for (const t of ["pv","wind","bess_mw","gas","electrolyser"]) {
    // With editable Design MW, relevance follows the visible values:
    // sizing caps > 0 can be built; fixed hypotheses use exact values > 0.
    can[t] = design ? design[t] > 0 : cl["max_"+t] > 0;
    has[t] = design ? design[t] > 0 : cl[t] > 0;
  }
  const firm = cl.firm_block > 0;
  const show = [];
  if (model === "sizing") {
    if (can.pv) show.push("capex_pv_m");
    if (can.wind) show.push("capex_wind_m");
    if (can.bess_mw) show.push("capex_bess_mw_m","capex_bess_mwh_m");
    if (can.gas) show.push("capex_gas_m");
    if (can.electrolyser) show.push("capex_electrolyser_m");
    show.push("opex_pct","wacc","life");
    if (can.electrolyser) show.push("h2_price");
    if (can.bess_mw) show.push("ancillary_price");
    if (can.gas) show.push("gas_cost","carbon_cost");
    if (can.bess_mw) show.push("bess_rte","bess_degradation");
    if (firm) show.push("firm_demand_mw","unserved_penalty");
    if (clusterKey==="zeeland") show.push("h2_target_kt","h2_storage_t","elec_sec_kwh_kg");
  } else if (model === "dispatch") {
    // Representative operating inputs per cluster, from the report.
    if (clusterKey==="brzezinka") show.push("ancillary_price","bess_rte","bess_degradation");
    else if (clusterKey==="ascenty") show.push("firm_demand_mw","ppa_price",
      "unserved_penalty","ancillary_price","bess_rte","bess_degradation");
    else if (clusterKey==="zeeland") show.push("h2_price","h2_target_kt","h2_storage_t",
      "elec_min_load_pct","elec_ramp_mw_h","elec_sec_kwh_kg","h2_shortfall_penalty",
      "ancillary_price","bess_rte","bess_degradation","elec_start_cost",
      "elec_min_up_h","elec_min_down_h","elec_degradation");
    else if (clusterKey==="rio_cullen") show.push("firm_demand_mw","unserved_penalty",
      "gas_cost","carbon_cost","gas_min_load_pct","gas_ramp_pct_h","gas_start_cost",
      "gas_min_up_h","gas_min_down_h","bess_rte","bess_degradation");
    else if (clusterKey==="centre_manche") show.push("ppa_price","ppa_share");
  } else if (model === "investment") {
    show.push("opex_pct","wacc","life","tax","gearing","debt_rate","debt_tenor","ppa_price","ppa_share");
    if (has.electrolyser) show.push("h2_price");
    if (has.gas) show.push("gas_cost","carbon_cost");
  } else if (model === "battery_stacking") {
    if (has.bess_mw || can.bess_mw)
      show.push("capex_bess_mw_m","capex_bess_mwh_m","ancillary_price","bess_rte","bess_degradation");
  } else if (model === "ppa_portfolio") {
    show.push("ppa_price","ppa_share");
    if (firm) show.push("firm_demand_mw","unserved_penalty");
  } else if (model === "ems_performance") {
    if (has.bess_mw) show.push("bess_rte","bess_degradation");
  }
  return Object.keys(PARAMETERS).filter(k => show.includes(k));
}

export function addableParameters(model, clusterKey, alreadyShown=[], design=null) {
  const shown = new Set([...relevantParameters(model, clusterKey, design), ...alreadyShown]);
  return Object.keys(PARAMETERS).filter(k => !shown.has(k));
}

// ---- profiles.py ----
export function profiles(cluster, resourceMult=1.0) {
  const pv_cf=[], wind_cf=[], price=[];
  for (let d=0; d<12; d++) {
    const season = Math.sin(2*Math.PI*(d*30.4-80)/365);
    for (let h=0; h<24; h++) {
      const t = d*24+h;
      const noise = 0.5 + 0.5*Math.sin(t*12.9898)*Math.sin(t*3.7);
      let solar = Math.max(0, Math.sin(Math.PI*(h-6)/12)) ** 1.4;
      solar *= (0.72+0.38*season)*(0.55+0.45*noise);
      pv_cf.push(Math.min(0.95, solar*cluster.solar_scale*resourceMult));
      const wind = 0.38 + 0.16*Math.sin(t/29.0) - 0.10*season + 0.10*(noise-0.5);
      wind_cf.push(Math.min(0.95, Math.max(0.02, wind*cluster.wind_scale*resourceMult)));
      const shape = 1 + 0.45*Math.exp(-((h-19)**2)/6) + 0.25*Math.exp(-((h-8)**2)/4)
        - 0.38*Math.max(0, Math.sin(Math.PI*(h-9)/8));
      price.push(cluster.price * shape * (1-0.08*season));
    }
  }
  return [pv_cf, wind_cf, price];
}
export function crf(rate, years) {
  return rate > 0 ? rate*(1+rate)**years/((1+rate)**years-1) : 1/years;
}
export function irrOf(capex, annualCf, years) {
  const npv = r => -capex + annualCf*(Math.abs(r)>1e-9 ? (1-(1+r)**-years)/r : years);
  let lo=-0.9, hi=3.0;
  if (npv(lo)*npv(hi) > 0) return NaN;
  for (let i=0;i<90;i++){ const mid=(lo+hi)/2;
    if (npv(lo)*npv(mid) <= 0) hi=mid; else lo=mid; }
  return (lo+hi)/2;
}
const round = (v,d) => { const f=10**d; return Math.round(v*f)/f + 0.0; };

// ---- shared finance (simulation.py / milp.py identical block) ----
function finance(p, capex, revenue, fuelCarbon, useful) {
  const opex = capex*p.opex_pct/100;
  const ebitda = revenue - fuelCarbon - opex;
  const dep = capex/p.life;
  const cf = ebitda - Math.max(0, ebitda-dep)*p.tax/100;
  const r = p.wacc/100, life = Math.trunc(p.life);
  const npv = -capex + cf*(1-(1+r)**-life)/r;
  const debt = capex*p.gearing/100, tenor = Math.trunc(p.debt_tenor);
  const debtService = debt>0 ? debt*crf(p.debt_rate/100, tenor) : 0;
  const eqNpv = rate => { let s=-(capex-debt);
    for (let y=1;y<=life;y++) s += ((y<=tenor?cf-debtService:cf))/(1+rate)**y; return s; };
  let lo=-0.9, hi=3.0, equityIrr=NaN;
  if (capex-debt>0 && eqNpv(lo)*eqNpv(hi)<0) {
    for (let i=0;i<90;i++){ const mid=(lo+hi)/2;
      if (eqNpv(lo)*eqNpv(mid)<=0) hi=mid; else lo=mid; }
    equityIrr=(lo+hi)/2;
  }
  return {
    capex:round(capex,1), revenue:round(revenue,1), fuel_carbon:round(fuelCarbon,1),
    opex:round(opex,1), ebitda:round(ebitda,1), annual_cashflow:round(cf,1),
    project_npv:round(npv,1), project_irr_pct:round(100*irrOf(capex,cf,life),1),
    equity_npv:round(eqNpv(r+0.03),1), equity_irr_pct:round(100*equityIrr,1),
    lcoe_eur_mwh: useful ? round((capex*crf(r,life)+opex+fuelCarbon)*1e6/useful,1) : null,
    dscr: debtService ? round(cf/debtService,2) : null,
    payback_years: cf>0 ? round(capex/cf,1) : null,
  };
}
function annualBlock(potential, usedRen, exportMwh, served, demandAnnual, elecMwh,
                     h2Kt, gasMwh, dischargeMwh, bessMwh, capture) {
  return {
    renewable_potential_twh:round(potential/1e6,3),
    renewable_used_twh:round(usedRen/1e6,3),
    curtailment_pct: potential ? round(100*(1-usedRen/potential),1) : 0,
    export_twh:round(exportMwh/1e6,3), firm_served_twh:round(served/1e6,3),
    firmness_pct: demandAnnual ? round(100*served/demandAnnual,1) : null,
    electrolyser_twh:round(elecMwh/1e6,3), h2_kt:round(h2Kt,1),
    gas_twh:round(gasMwh/1e6,3),
    battery_cycles: bessMwh ? round(dischargeMwh/bessMwh,0) : 0,
    capture_price_eur_mwh: Number.isNaN(capture) ? null : round(capture,1),
    co2_kt:round(gasMwh*0.37/1000,1),
  };
}
function avgDay(series) {
  const out={};
  for (const v of ["pv_use","wind_use","gas","charge","discharge","export","elec"]) {
    out[v]=Array.from({length:24},(_,h)=>{
      let s=0; for(let d=0;d<12;d++) s+=series[v][d*24+h]; return round(s/12,1); });
  }
  return out;
}
function prepare(model, clusterKey, scenarioKey, inputs) {
  const p = {...DEFAULTS, ...(inputs||{})};
  const cl = {...CLUSTERS[clusterKey]}, sc = SCENARIOS[scenarioKey];
  const design = designOverrides(clusterKey, inputs);
  if (design) {
    // Visible Design MW replaces every hidden design/cap/floor value.
    for (const k of CAP) {
      cl[k]=design[k]; cl["max_"+k]=design[k];
      cl["min_"+k]=Math.min(CLUSTERS[clusterKey]["min_"+k]||0, design[k]);
    }
    if(design.bess_mw===0||design.bess_mwh===0){design.bess_mw=0;design.bess_mwh=0;cl.bess_mw=0;cl.bess_mwh=0;cl.max_bess_mw=0;cl.max_bess_mwh=0;cl.min_bess_mw=0;cl.min_bess_mwh=0;}
    cl.grid_cap=design.grid_cap;
    cl.design_edited=true;
  }
  for (const k of CAPEX_KEYS) p[k] *= sc.capex;
  if ("wind_capex_m" in cl && !(inputs && "capex_wind_m" in inputs))
    p.capex_wind_m = cl.wind_capex_m * sc.capex;
  if ("ppa_price" in cl && !(inputs && "ppa_price" in inputs))
    p.ppa_price = cl.ppa_price;
  const [pv_cf, wind_cf, rawPrice] = profiles(cl, sc.resource);
  return {p, cl, sc, pv_cf, wind_cf,
    price: rawPrice.map(v=>v*sc.price),
    demand: Array(HOURS).fill(p.firm_demand_mw>0?p.firm_demand_mw:cl.firm_block),
    ancillary: (["battery_stacking","sizing","dispatch"].includes(model)&&
      ["brzezinka","ascenty","zeeland"].includes(clusterKey))
      ? 0.3*p.ancillary_price*sc.ancillary : 0,
    gasUnitCost: (p.gas_cost+p.carbon_cost)*sc.fuel_carbon};
}

// ---- algorithms/milp.py via HiGHS LP text ----
function solveMilp(model, clusterKey, scenarioKey, inputs, algorithm, highs) {
  if (!highs) throw new Error("HiGHS solver not loaded yet");
  const ctx=prepare(model,clusterKey,scenarioKey,inputs);
  const {p, cl, sc} = ctx;
  const eta=Math.sqrt(p.bess_rte/100), sizing=model==="sizing";
  const ancillary=ctx.ancillary, gasUnitCost=ctx.gasUnitCost,
    h2Value=p.h2_price*1000/Math.max(p.elec_sec_kwh_kg,1);
  const VAR=["pv_use","wind_use","gas","charge","discharge","soc","export",
    "elec","unserved","reserve","u"];
  const hasBess=(sizing?cl.max_bess_mw:cl.bess_mw)>0;
  const hasGas=(sizing?cl.max_gas:cl.gas)>0;
  const hasElec=(sizing?cl.max_electrolyser:cl.electrolyser)>0;
  const minlp=algorithm==="minlp";
  const zeelandH2=clusterKey==="zeeland"; // H2 supply obligation in every hypothesis
  const zeelandDispatch=zeelandH2, zeelandMinlp=zeelandH2&&minlp;
  VAR.push("elec_on","batt_charge_on","gas_start","elec_start");
  if (zeelandH2) VAR.push("h2_storage_kg","h2_delivered_kg","h2_shortfall_kg","h2_excess_kg");
  if (minlp&&hasElec) VAR.push("h2_prod_kg",
    "elec_seg1","elec_seg2","elec_seg3","elec_seg4","elec_seg5",
    "elec_seg_on1","elec_seg_on2","elec_seg_on3","elec_seg_on4","elec_seg_on5");
  if (minlp&&hasGas) VAR.push("gas_seg1","gas_seg2","gas_seg_on1","gas_seg_on2");
  const elecCapMw=sizing?cl.max_electrolyser:cl.electrolyser;
  const elecMinMw=elecCapMw*p.elec_min_load_pct/100;
  const curveFrac=[p.elec_min_load_pct/100,0.30,0.45,0.60,0.80,1.00]
    .filter((v,i,a)=>i===0||v>a[i-1]);
  const kgAt=frac=>elecCapMw*frac*(1000/Math.max(p.elec_sec_kwh_kg,1))*
    (0.80+0.22*Math.exp(-((frac-0.6)**2)/0.08))/1.02;
  const curveMw=curveFrac.map(f=>elecCapMw*f), curveKg=curveFrac.map(kgAt);
  const gasCapMw=sizing?cl.max_gas:cl.gas;
  const gasFrac=[p.gas_min_load_pct/100,0.60,1.00].filter((v,i,a)=>i===0||v>a[i-1]);
  const gasMwPts=gasFrac.map(f=>gasCapMw*f), gasMult=[1.45,1.10,0.95];
  const kgPerMwh = 1000/Math.max(p.elec_sec_kwh_kg,1);
  const h2DemandKgH = p.h2_target_kt*1e6/8760;
  const nv=VAR.length, n=6+HOURS*nv;
  const idx=(t,v)=>6+t*nv+VAR.indexOf(v);
  const c=new Float64Array(n);
  const annualFactor=crf(p.wacc/100,Math.trunc(p.life))+p.opex_pct/100;
  if (sizing) CAPEX_KEYS.forEach((k,i)=>{
    if (!(cl.capex_excluded||[]).includes(CAP[i])) c[i]=annualFactor*p[k]*1e6; });
  for (let t=0;t<HOURS;t++) {
    const w=WEIGHT;
    c[idx(t,"export")]=-w*ctx.price[t];
    if ((cl.capex_excluded||[]).includes("wind"))
      c[idx(t,"wind_use")]=w*(cl.power_transfer_price||0);
    c[idx(t,"elec")]=zeelandH2?0:-w*h2Value;
    if (zeelandH2) {
      c[idx(t,"h2_delivered_kg")]=-w*p.h2_price;
      c[idx(t,"h2_shortfall_kg")]=w*p.h2_shortfall_penalty;
    }
    if (minlp) {
      c[idx(t,"elec_start")]=w*p.elec_start_cost;
      c[idx(t,"gas_start")]=w*p.gas_start_cost;
      c[idx(t,"elec")]+=w*p.elec_degradation;
    }
    c[idx(t,"reserve")]=-w*ancillary;
    c[idx(t,"gas")]=(minlp&&hasGas)?0:w*gasUnitCost;
    if (minlp&&hasGas) {
      c[idx(t,"u")]+=w*gasUnitCost*gasMult[0]*gasMwPts[0];
      for (let i=1;i<gasMwPts.length;i++)
        c[idx(t,"gas_seg"+i)]=w*gasUnitCost*gasMult[i];
    }
    c[idx(t,"unserved")]=w*p.unserved_penalty + w*p.ppa_price;
    const throughput = p.bess_degradation/2;
    c[idx(t,"charge")]=w*throughput; c[idx(t,"discharge")]=w*throughput;
  }
  const rows=[]; // [coefs {j:v}, lo, hi]
  const add=(coefs,lo,hi)=>rows.push([coefs,lo,hi]);
  const minUpDown=(t,onVar,startVar,upH,downH)=>{
    upH=Math.max(1,Math.round(upH)); downH=Math.max(1,Math.round(downH));
    if (t+upH<=HOURS){ const row={[idx(t,startVar)]:-upH};
      for(let k=0;k<upH;k++) row[idx(t+k,onVar)]=1; add(row,0,Infinity); }
    if (downH>1&&t>0&&t+downH<=HOURS){
      const row={[idx(t-1,onVar)]:-downH,[idx(t,onVar)]:downH};
      for(let k=0;k<downH;k++) row[idx(t+k,onVar)]=(row[idx(t+k,onVar)]||0)-1;
      add(row,-downH,Infinity); }
  };
  // Legacy 1-6h battery-duration coupling only without Design MW input;
  // edited MW/MWh values are honoured exactly, with no hidden ratio rule.
  if (!cl.design_edited) { add({3:1,2:-6},-Infinity,0); add({2:1,3:-1},-Infinity,0); }
  for (let t=0;t<HOURS;t++) {
    add({[idx(t,"pv_use")]:1,[idx(t,"wind_use")]:1,[idx(t,"gas")]:1,
      [idx(t,"discharge")]:1,[idx(t,"unserved")]:1,[idx(t,"export")]:-1,
      [idx(t,"charge")]:-1,[idx(t,"elec")]:-1}, ctx.demand[t], ctx.demand[t]);
    add({[idx(t,"pv_use")]:1,0:-ctx.pv_cf[t]},-Infinity,0);
    add({[idx(t,"wind_use")]:1,1:-ctx.wind_cf[t]},-Infinity,0);
    add({[idx(t,"charge")]:1,2:-1},-Infinity,0);
    add({[idx(t,"discharge")]:1,[idx(t,"reserve")]:1,2:-1},-Infinity,0);
    add({[idx(t,"soc")]:1,3:-1},-Infinity,0);
    add({[idx(t,"reserve")]:1,[idx(t,"soc")]:-1},-Infinity,0);
    add({[idx(t,"gas")]:1,4:-1},-Infinity,0);
    add({[idx(t,"elec")]:1,5:-1},-Infinity,0);
    const bigM=Math.max(cl.max_gas,cl.gas,1.0);
    add({[idx(t,"gas")]:1,[idx(t,"u")]:-bigM},-Infinity,0);
    const minLoad=p.gas_min_load_pct/100*(sizing?Math.min(bigM,25.0):cl.gas);
    add({[idx(t,"gas")]:1,[idx(t,"u")]:-minLoad},0,Infinity);
    const prev=t%24?idx(t-1,"soc"):idx(t+23,"soc");
    add({[idx(t,"soc")]:1,[prev]:-1,[idx(t,"charge")]:-eta,
      [idx(t,"discharge")]:1/eta},0,0);
    // universal operating constraints (every cluster)
    if (hasBess) {
      const bessBig=Math.max(cl.max_bess_mw,1);
      add({[idx(t,"charge")]:1,[idx(t,"batt_charge_on")]:-bessBig},-Infinity,0);
      add({[idx(t,"discharge")]:1,[idx(t,"batt_charge_on")]:bessBig},-Infinity,bessBig);
    }
    add({[idx(t,"export")]:1,[idx(t,"reserve")]:1},-Infinity,cl.grid_cap);
    if (hasElec) {
      add({[idx(t,"elec")]:1,[idx(t,"elec_on")]:-elecCapMw},-Infinity,0);
      add({[idx(t,"elec")]:1,[idx(t,"elec_on")]:-elecMinMw},0,Infinity);
      if (t>0) {
        add({[idx(t,"elec")]:1,[idx(t-1,"elec")]:-1},-Infinity,p.elec_ramp_mw_h);
        add({[idx(t,"elec")]:-1,[idx(t-1,"elec")]:1},-Infinity,p.elec_ramp_mw_h);
      }
    }
    if (minlp&&hasGas) {
      const row={[idx(t,"gas")]:1,[idx(t,"u")]:-gasMwPts[0]};
      for (let i=1;i<gasMwPts.length;i++) {
        row[idx(t,"gas_seg"+i)]=-1;
        add({[idx(t,"gas_seg"+i)]:1,[idx(t,"gas_seg_on"+i)]:-(gasMwPts[i]-gasMwPts[i-1])},-Infinity,0);
        add({[idx(t,"gas_seg_on"+i)]:1,[idx(t,i===1?"u":"gas_seg_on"+(i-1))]:-1},-Infinity,0);
      }
      add(row,0,0);
      if (t>0) {
        const ramp=gasCapMw*p.gas_ramp_pct_h/100;
        add({[idx(t,"gas")]:1,[idx(t-1,"gas")]:-1},-Infinity,ramp);
        add({[idx(t,"gas")]:-1,[idx(t-1,"gas")]:1},-Infinity,ramp);
        add({[idx(t,"gas_start")]:1,[idx(t,"u")]:-1,[idx(t-1,"u")]:1},0,Infinity);
      }
      minUpDown(t,"u","gas_start",p.gas_min_up_h,p.gas_min_down_h);
    }
    if (minlp&&hasElec&&!zeelandH2) {
      const loadRow={[idx(t,"elec")]:1,[idx(t,"elec_on")]:-elecMinMw};
      const kgRow={[idx(t,"h2_prod_kg")]:1,[idx(t,"elec_on")]:-curveKg[0]};
      for (let i=1;i<curveMw.length;i++) {
        loadRow[idx(t,"elec_seg"+i)]=-1;
        kgRow[idx(t,"elec_seg"+i)]=-(curveKg[i]-curveKg[i-1])/(curveMw[i]-curveMw[i-1]);
        add({[idx(t,"elec_seg"+i)]:1,[idx(t,"elec_seg_on"+i)]:-(curveMw[i]-curveMw[i-1])},-Infinity,0);
        add({[idx(t,"elec_seg_on"+i)]:1,[idx(t,i===1?"elec_on":"elec_seg_on"+(i-1))]:-1},-Infinity,0);
      }
      add(loadRow,0,0); add(kgRow,0,0);
      if (t>0) add({[idx(t,"elec_start")]:1,[idx(t,"elec_on")]:-1,[idx(t-1,"elec_on")]:1},0,Infinity);
      minUpDown(t,"elec_on","elec_start",p.elec_min_up_h,p.elec_min_down_h);
    }
    if (zeelandH2) {
      // continuous H2 delivery obligation: delivered + shortfall = demand
      add({[idx(t,"h2_delivered_kg")]:1,[idx(t,"h2_shortfall_kg")]:1},
        h2DemandKgH,h2DemandKgH);
      // H2 storage balance (cyclic over the representative period):
      // storage_t = storage_{t-1} + production - delivered
      const prevH2=t>0?idx(t-1,"h2_storage_kg"):idx(HOURS-1,"h2_storage_kg");
      // excess H2 (spot/vent at EUR 0) keeps small-storage cases feasible:
      // shortfall is reported instead of an infeasible model
      if (zeelandMinlp) {
        add({[idx(t,"h2_storage_kg")]:1,[prevH2]:-1,
          [idx(t,"h2_prod_kg")]:-1,[idx(t,"h2_delivered_kg")]:1,
          [idx(t,"h2_excess_kg")]:1},0,0);
        // load = min load (if on) + ordered curve segments
        const loadRow={[idx(t,"elec")]:1,[idx(t,"elec_on")]:-elecMinMw};
        const kgRow={[idx(t,"h2_prod_kg")]:1,[idx(t,"elec_on")]:-curveKg[0]};
        for (let i=1;i<curveMw.length;i++) {
          loadRow[idx(t,"elec_seg"+i)]=-1;
          kgRow[idx(t,"elec_seg"+i)]=-(curveKg[i]-curveKg[i-1])/(curveMw[i]-curveMw[i-1]);
          add({[idx(t,"elec_seg"+i)]:1,
            [idx(t,"elec_seg_on"+i)]:-(curveMw[i]-curveMw[i-1])},-Infinity,0);
          add({[idx(t,"elec_seg_on"+i)]:1,
            [idx(t,i===1?"elec_on":"elec_seg_on"+(i-1))]:-1},-Infinity,0);
        }
        add(loadRow,0,0); add(kgRow,0,0);
        // start-up detection + minimum up/down times
        if (t>0) add({[idx(t,"elec_start")]:1,[idx(t,"elec_on")]:-1,
          [idx(t-1,"elec_on")]:1},0,Infinity);
        const upH=Math.max(1,Math.round(p.elec_min_up_h));
        const downH=Math.max(1,Math.round(p.elec_min_down_h));
        if (t+upH<=HOURS) {
          const row={[idx(t,"elec_start")]:-upH};
          for (let k=0;k<upH;k++) row[idx(t+k,"elec_on")]=1;
          add(row,0,Infinity);
        }
        if (t>0 && t+downH<=HOURS) {
          const row={[idx(t-1,"elec_on")]:-downH,[idx(t,"elec_on")]:downH};
          for (let k=0;k<downH;k++) row[idx(t+k,"elec_on")]=(row[idx(t+k,"elec_on")]||0)-1;
          add(row,-downH,Infinity);
        }
      } else {
        add({[idx(t,"h2_storage_kg")]:1,[prevH2]:-1,
          [idx(t,"elec")]:-kgPerMwh,[idx(t,"h2_delivered_kg")]:1,
          [idx(t,"h2_excess_kg")]:1},0,0);
      }
    }
  }
  if (zeelandH2) {
    // annual H2 supply obligation: weighted production >= target (kg/yr)
    const prod={};
    for (let t=0;t<HOURS;t++)
      prod[idx(t,zeelandMinlp?"h2_prod_kg":"elec")]=WEIGHT*(zeelandMinlp?1:kgPerMwh);
    add(prod,p.h2_target_kt*1e6,Infinity);
  }
  const lb=new Float64Array(n), ub=new Float64Array(n).fill(Infinity);
  const defaults=[cl.pv,cl.wind,cl.bess_mw,cl.bess_mwh,cl.gas,cl.electrolyser];
  const maxima=[cl.max_pv,cl.max_wind,cl.max_bess_mw,cl.max_bess_mwh,cl.max_gas,cl.max_electrolyser];
  for (let i=0;i<6;i++) {
    if (sizing) { lb[i]=cl["min_"+CAP[i]]||0; ub[i]=maxima[i]; }
    else { lb[i]=defaults[i]; ub[i]=defaults[i]; }
  }
  for (let t=0;t<HOURS;t++) {
    ub[idx(t,"export")]=cl.grid_cap;
    ub[idx(t,"unserved")]=ctx.demand[t];
    ub[idx(t,"u")]=1;
    ub[idx(t,"elec_on")]=1; ub[idx(t,"batt_charge_on")]=1;
    ub[idx(t,"gas_start")]=1; ub[idx(t,"elec_start")]=1;
    if (zeelandH2) {
      ub[idx(t,"h2_storage_kg")]=p.h2_storage_t*1000;
      ub[idx(t,"h2_delivered_kg")]=h2DemandKgH;
      ub[idx(t,"h2_shortfall_kg")]=h2DemandKgH;
    }
    if (minlp&&hasElec) for (let i=1;i<curveMw.length;i++) ub[idx(t,"elec_seg_on"+i)]=1;
    if (minlp&&hasGas) for (let i=1;i<gasMwPts.length;i++) ub[idx(t,"gas_seg_on"+i)]=1;
  }
  // build CPLEX LP text
  const fmt=v=>Number(v.toPrecision(12)).toString();
  const term=(coef,j)=>`${coef<0?"-":"+"} ${fmt(Math.abs(coef))} x${j}`;
  let lp="Minimize\n obj:";
  for (let j=0;j<n;j++) if (c[j]!==0) lp+=` ${term(c[j],j)}`;
  lp+="\nSubject To\n";
  rows.forEach(([coefs,lo,hi],r)=>{
    const expr=Object.entries(coefs).filter(([,v])=>v!==0)
      .map(([j,v])=>term(v,j)).join(" ");
    if (lo===hi) lp+=` r${r}: ${expr} = ${fmt(lo)}\n`;
    else if (hi!==Infinity) lp+=` r${r}: ${expr} <= ${fmt(hi)}\n`;
    else lp+=` r${r}: ${expr} >= ${fmt(lo)}\n`;
  });
  lp+="Bounds\n";
  for (let j=0;j<n;j++) {
    if (lb[j]===ub[j]) lp+=` x${j} = ${fmt(lb[j])}\n`;
    else if (ub[j]!==Infinity) lp+=` ${fmt(lb[j])} <= x${j} <= ${fmt(ub[j])}\n`;
    else if (lb[j]!==0) lp+=` x${j} >= ${fmt(lb[j])}\n`;
  }
  if (algorithm!=="lp") { // LP relaxes every binary
    const binaryVars=[...(hasGas?["u","gas_start"]:[]),
      ...(hasElec?["elec_on","elec_start"]:[]),
      ...(hasBess&&ancillary>0?["batt_charge_on"]:[]),
      ...(minlp&&hasElec?curveMw.slice(1).map((_,i)=>"elec_seg_on"+(i+1)):[]),
      ...(minlp&&hasGas?gasMwPts.slice(1).map((_,i)=>"gas_seg_on"+(i+1)):[])];
    lp+="Generals\n";
    for (let t=0;t<HOURS;t++) for (const v of binaryVars) lp+=` x${idx(t,v)}`;
    lp+="\n";
  }
  lp+="End\n";
  const res=highs.solve(lp,{output_flag:false,time_limit:60,mip_rel_gap:0.03});
  if (res.Status!=="Optimal" && res.Status!=="Time limit reached")
    throw new Error(`${algorithm.toUpperCase()} failed: ${res.Status}`);
  const x=Array.from({length:n},(_,j)=>res.Columns["x"+j]?.Primal??0);
  const caps=Object.fromEntries(CAP.map((k,i)=>[k,x[i]]));
  const series={};
  for (const v of VAR) series[v]=Array.from({length:HOURS},(_,t)=>x[idx(t,v)]);
  const annual=a=>a.reduce((s,v)=>s+v,0)*WEIGHT;
  const potential=annual(ctx.pv_cf.map((v,t)=>v*caps.pv+ctx.wind_cf[t]*caps.wind));
  const usedRen=annual(series.pv_use.map((v,t)=>v+series.wind_use[t]));
  const exportMwh=annual(series.export), elecMwh=annual(series.elec);
  const served=annual(ctx.demand.map((d,t)=>d-series.unserved[t]));
  const exportSum=series.export.reduce((a,b)=>a+b,0);
  const capture=exportSum>0
    ? series.export.reduce((s,v,t)=>s+v*ctx.price[t],0)/exportSum : NaN;
  const share=p.ppa_share/100;
  const h2DeliveredKg=zeelandH2?annual(series.h2_delivered_kg):elecMwh*kgPerMwh;
  const h2ShortfallKg=zeelandH2?annual(series.h2_shortfall_kg):0;
  const revenue=(exportMwh*(share*p.ppa_price+(1-share)*(Number.isNaN(capture)?0:capture))
    + served*p.ppa_price + (zeelandH2?h2DeliveredKg*p.h2_price:elecMwh*h2Value)
    + annual(series.reserve)*ancillary)/1e6;
  const excluded=cl.capex_excluded||[];
  const fuelCarbon=annual(series.gas)*gasUnitCost/1e6 +
    (excluded.includes("wind")?annual(series.wind_use)*(cl.power_transfer_price||0)/1e6:0) +
    (annual(series.charge)+annual(series.discharge))*p.bess_degradation/2/1e6 +
    (zeelandH2?h2ShortfallKg*p.h2_shortfall_penalty/1e6:0) +
    (minlp?(annual(series.elec_start)*p.elec_start_cost+
      annual(series.gas_start)*p.gas_start_cost+
      elecMwh*p.elec_degradation)/1e6:0);
  const capex=CAP.reduce((s,k,i)=>s+(excluded.includes(k)?0:caps[k]*p[CAPEX_KEYS[i]]),0);
  const useful=served+exportMwh+elecMwh;
  const fin=finance(p,capex,revenue,fuelCarbon,useful);
  const out={
    model, model_label:MODELS[model], cluster:cl.name, scenario:sc.name,
    solver:`${algorithm} (HiGHS), 288 representative hours weighted to 8,760`,
    design_mw:Object.fromEntries(CAP.map(k=>[k,round(caps[k],1)])),
    annual:annualBlock(potential,usedRen,exportMwh,served,annual(ctx.demand),
      elecMwh,h2DeliveredKg/1e6,annual(series.gas),annual(series.discharge),
      caps.bess_mwh,capture),
    finance_eur_m:fin,
    dispatch_avg_day:avgDay(series),
    assumptions:"Synthetic profiles/prices; Design MW defaults to report capacities and is editable (caps in Sizing, exact design otherwise); capex/finance are editable screening assumptions.",
    _cashflow:fin.annual_cashflow,
  };
  out.annual.ancillary_reserve_mwh=round(annual(series.reserve),0);
  if (minlp&&hasGas) out.annual.gas_starts=round(annual(series.gas_start),0);
  if (minlp&&hasElec) {
    out.annual.electrolyser_starts=round(annual(series.elec_start),0);
    out.annual.electrolyser_sec_kwh_kg=round(elecMwh*1000/Math.max(annual(series.h2_prod_kg),1),1);
  }
  out.solver=algorithm==="lp"
    ? "LP relaxation (HiGHS): fractional commitment, optimistic bound; 288 representative hours weighted to 8,760"
    : minlp ? "MINLP (HiGHS): nonlinear part-load efficiency curves, start costs, min up/down times; 288 representative hours weighted to 8,760"
    : "MILP (HiGHS): integer commitment, linear equipment curves; 288 representative hours weighted to 8,760";
  if (zeelandH2) {
    const avgElec=series.elec.reduce((a,b)=>a+b,0)/HOURS;
    Object.assign(out.annual,{
      h2_produced_kt:round((zeelandMinlp?annual(series.h2_prod_kg):elecMwh*kgPerMwh)/1e6,1),
      h2_delivered_kt:round(h2DeliveredKg/1e6,1),
      h2_shortfall_kt:round(h2ShortfallKg/1e6,2),
      h2_compliance_pct:round(100*h2DeliveredKg/Math.max(p.h2_target_kt*1e6,1),1),
      electrolyser_avg_mw:round(avgElec,1),
      electrolyser_utilisation_pct:cl.electrolyser?round(100*avgElec/cl.electrolyser,1):null,
      h2_storage_max_t:round(Math.max(...series.h2_storage_kg)/1000,1),
      ancillary_reserve_mwh:round(annual(series.reserve),0),
    });
    out.dispatch_avg_day.h2_storage_t=Array.from({length:24},(_,h)=>{
      let s=0; for(let d=0;d<12;d++) s+=series.h2_storage_kg[d*24+h];
      return round(s/12/1000,1); });
  }
  if (model==="ems_performance") out.kpi_deviation={
    note:"Actual = -8% renewable yield, battery RTE 88%->82%, 4% extra downtime (assumed derates)",
    renewable_yield_deviation_pct:-8.0, battery_rte_forecast_pct:p.bess_rte,
    battery_rte_actual_pct:82.0, availability_deviation_pct:-4.0,
    revenue_at_risk_eur_m:round(0.08*revenue,1),
    diagnosis_order:["weather/resource","availability","curtailment/grid","battery losses","residual/model error"]};
  return out;
}

// ---- engine.py ----
export function solve(model="sizing", clusterKey="brzezinka", scenarioKey="base",
                      inputs=null, algorithm="milp", highs=null) {
  const start=performance.now();
  if (!["lp","milp","minlp"].includes(algorithm))
    throw new Error(`unknown algorithm ${algorithm}`);
  const result=solveMilp(model,clusterKey,scenarioKey,inputs,algorithm,highs);
  delete result._unserved_mwh;
  result.algorithm=algorithm;
  result.algorithm_label=ALGORITHMS[algorithm];
  result.algorithm_note=ALGORITHM_NOTES[algorithm];
  result.runtime_s=round((performance.now()-start)/1000,2);
  if (model==="ems_performance" && !result.kpi_deviation) {
    const rev=result.finance_eur_m.revenue;
    result.kpi_deviation={
      note:"Actual = -8% renewable yield, battery RTE 88%->82%, 4% extra downtime (assumed derates)",
      renewable_yield_deviation_pct:-8.0, battery_rte_actual_pct:82.0,
      availability_deviation_pct:-4.0, revenue_at_risk_eur_m:round(0.08*rev,1),
      diagnosis_order:["weather/resource","availability","curtailment/grid","battery losses","residual/model error"]};
  }
  // cash-flow series for chart: -capex year 0, flat annual CF, debt phase
  const p={...DEFAULTS,...(inputs||{})};
  const capex=result.finance_eur_m.capex, cf=result._cashflow;
  const debt=capex*p.gearing/100, tenor=Math.trunc(p.debt_tenor);
  const ds=debt>0?debt*crf(p.debt_rate/100,tenor):0;
  result.cashflow={capex, annual_cf:cf, debt_service:round(ds,1),
    equity_cf_tenor:round(cf-ds,1), life:Math.trunc(p.life), tenor};
  delete result._cashflow;
  return result;
}

