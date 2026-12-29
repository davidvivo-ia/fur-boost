/** Builds the About tab skeleton when index.html has only a minimal #about-body. */
export function ensureAboutSkeleton() {
  if (document.getElementById('headline')) return;
  const about = document.getElementById('about');
  if (!about) return;
  const body = about.querySelector('#about-body') || about;
  body.innerHTML = `
    <div id="how-contents" class="contents" role="navigation" aria-label="How it works, contents"></div>
    <div class="grid three">
      <div class="card"><h3 id="how-data">Data</h3><p>PetFinder.my adoption records (14,993 listings). No raw data ships with this site.</p></div>
      <div class="card"><h3 id="how-model">Model</h3><p>LightGBM with <span id="form-inputs">28</span> form inputs, plus description and cover photo scores. AUC <b id="auc"></b> with photo, <b id="auc-np"></b> without.</p></div>
      <div class="card"><h3 id="how-validation">Validation</h3><p>5-fold linked-rescuer CV, fixed seed, locked fifth. Nothing about who lists.</p></div>
      <div class="card"><h3 id="how-browser">Runs in your browser</h3><p>Models and scores stay on this device. Photo model fetched only when needed.</p></div>
    </div>
    <h3 class="section" id="how-calibration">Does 40% mean 40%?</h3>
    <div class="card"><p id="cal"></p><div id="cal-chart"></div></div>
    <h3 class="section" id="how-headline">The headline, checked</h3>
    <div class="card"><div class="scroll"><table id="headline" class="cards"></table></div><p class="note" id="headline-note"></p>
      <div class="scroll"><table id="fair" class="cards"></table></div><p class="note" id="fair-note"></p>
      <div class="scroll"><table id="more-download" class="cards"></table></div><p class="note" id="more-download-note"></p></div>
    <h3 class="section" id="how-ladder">What each source adds</h3>
    <div class="card"><div class="scroll"><table id="ladder" class="cards"></table></div><p class="note" id="ladder-note"></p></div>
    <h3 class="section" id="how-within">Do a few shelters carry it?</h3>
    <div class="card"><div class="scroll"><table id="within" class="cards"></table></div><p class="note" id="within-note"></p></div>
    <h3 class="section" id="how-subgroups">Where it is weaker</h3>
    <div class="card"><div class="scroll"><table id="subgroups" class="cards"></table></div><p class="note" id="subgroups-note"></p></div>
    <h3 class="section" id="how-checks">Is the score flattering?</h3>
    <div class="card"><div class="scroll"><table id="checks" class="cards"></table></div><p class="note" id="checks-note"></p></div>
    <h3 class="section" id="how-audit">Attacks on our number</h3>
    <div class="card"><div class="scroll"><table id="audit" class="cards"></table></div><p class="note" id="audit-note"></p></div>
    <h3 class="section" id="how-traffic">Views or the picture?</h3>
    <div class="card"><div class="scroll"><table id="traffic" class="cards"></table></div><p class="note" id="traffic-note"></p><div id="traffic-limits"></div></div>
    <h3 class="section" id="how-cover">A different cover</h3>
    <div class="card"><div class="scroll"><table id="cover" class="cards"></table></div><p class="note" id="cover-note"></p>
      <div class="scroll"><table id="cover-check" class="cards"></table></div><p class="note" id="cover-check-note"></p>
      <div class="scroll"><table id="cover-slot" class="cards"></table></div><p class="note" id="cover-slot-note"></p></div>
    <h3 class="section" id="how-levers">What a boost can buy</h3>
    <div class="card"><div class="scroll"><table id="levers" class="cards"></table></div><p class="note" id="levers-note"></p>
      <div id="fee-check"></div><p class="note" id="fee-check-note"></p></div>
    <h3 class="section" id="how-timing">When to help, and whom the list misses</h3>
    <div class="card"><div class="scroll"><table id="timing" class="cards"></table></div><p class="note" id="timing-note"></p>
      <div class="scroll"><table id="onetime" class="cards"></table></div><p class="note" id="onetime-note"></p>
      <div class="scroll"><table id="pilot" class="cards"></table></div><p class="note" id="pilot-note"></p></div>
    <h3 class="section" id="how-outside">What other studies found, checked here</h3>
    <div class="card"><div class="scroll"><table id="outside" class="cards"></table></div><p class="note" id="outside-note"></p></div>
    <h3 class="section" id="how-tried">What we tried and did not keep</h3>
    <div class="card"><div class="scroll"><table id="tried" class="cards"></table></div><p class="note" id="tried-note"></p></div>
    <p class="note">Full detail in the <a href="https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps" target="_blank" rel="noopener">main notebook</a> and ANALYSIS.md.</p>
  `;
}
