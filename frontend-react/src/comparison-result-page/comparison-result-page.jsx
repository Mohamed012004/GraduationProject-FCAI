import React from "react";
import "./comparison-result-page.css";

const ComparisonResultPage = ({ result, onReset }) => {
  if (!result) return null;

  const { device_a: reqA, device_b: reqB, ai_comparison } = result;
  const a = ai_comparison.device_a;
  const b = ai_comparison.device_b;
  const comp_result = ai_comparison.comp_result || "";

  const priceA = a.price || reqA?.price;
  const priceB = b.price || reqB?.price;

  const overallWinnerIsA = a.final_score >= b.final_score;
  const winnerName  = overallWinnerIsA ? a.model : b.model;
  const winnerScore = overallWinnerIsA ? a.final_score : b.final_score;
  const winnerReason = comp_result.split(/(?<=[.!])\s+/).slice(0,2).join(" ");

  // Core metrics
  const coreMetrics = [
    { label: "CPU Performance",  scoreA: a.cpu_score,     scoreB: b.cpu_score     },
    { label: "GPU Performance",  scoreA: a.gpu_score,     scoreB: b.gpu_score     },
    { label: "RAM Speed",        scoreA: a.ram_score,     scoreB: b.ram_score     },
    { label: "Storage Speed",    scoreA: a.storage_score, scoreB: b.storage_score },
    { label: "Screen Quality",   scoreA: a.screen_score,  scoreB: b.screen_score  },
  ];

  // Use case metrics with analysis
  const useCaseMetrics = [
    a.gaming_score        != null && { label: "Gaming",           icon: "🎮", scoreA: a.gaming_score,        scoreB: b.gaming_score,        analysisA: a.gaming_analysis,        analysisB: b.gaming_analysis        },
    a.design_editing_score != null && { label: "Design & Editing", icon: "🎨", scoreA: a.design_editing_score, scoreB: b.design_editing_score, analysisA: a.design_editing_analysis, analysisB: b.design_editing_analysis },
    a.programming_score   != null && { label: "Programming",      icon: "💻", scoreA: a.programming_score,   scoreB: b.programming_score,   analysisA: a.programming_analysis,   analysisB: b.programming_analysis   },
    a.office_work_score   != null && { label: "Office Work",       icon: "📋", scoreA: a.office_work_score,   scoreB: b.office_work_score,   analysisA: a.office_work_analysis,   analysisB: b.office_work_analysis   },
  ].filter(Boolean);

  // Pros & Cons — split on newline OR bullet character •
  const parseLines = (str) =>
    str
      ? str.split(/\n|•/).map(s => s.replace(/^[•\-]\s*/, "").trim()).filter(Boolean)
      : [];

  const prosA = parseLines(a.advantages);
  const consA = parseLines(a.disadvantages);
  const prosB = parseLines(b.advantages);
  const consB = parseLines(b.disadvantages);

  const ScoreBar = ({ score, winner }) => (
    <div className="crp-bar-wrap">
      <div className="crp-bar-track">
        <div className="crp-bar-fill" style={{ width: `${score}%`, background: winner ? "#2563eb" : "#d1d5db" }} />
      </div>
      <span className={`crp-bar-score ${winner ? "crp-bar-score-win" : ""}`}>{score}/100</span>
    </div>
  );

  return (
    <div className="crp-page">
      <div className="crp-container">

        {/* Header */}
        <div className="crp-header">
          <h1 className="crp-title">Compare Devices</h1>
          <p className="crp-subtitle">Make informed decisions by comparing specifications, performance, and value of different computers side by side.</p>
        </div>

        {/* Device cards */}
        <div className="crp-devices-row">
          {[{d: a, price: priceA}, {d: b, price: priceB}].map(({d, price}, idx) => {
            const valueScore = Math.round((d.final_score * 0.7) + ((price ? Math.max(0, 100 - price / 50) : 50) * 0.3));
            const overallColor = d.final_score >= 85 ? "#16a34a" : d.final_score >= 70 ? "#d97706" : "#dc2626";
            const valueColor   = valueScore   >= 75 ? "#16a34a" : valueScore   >= 55 ? "#d97706" : "#dc2626";
            return (
              <div key={idx} className="crp-device-card">
                <div className="crp-device-img-wrap">
                  <div className="crp-device-img-placeholder">
                    <svg viewBox="0 0 420 260" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid slice">
                      {/* Background gradient */}
                      <defs>
                        <linearGradient id={`bgGrad${idx}`} x1="0%" y1="0%" x2="100%" y2="100%">
                          <stop offset="0%" stopColor={idx===0?"#0f172a":"#0c1a2e"} />
                          <stop offset="100%" stopColor={idx===0?"#1e1b4b":"#042c53"} />
                        </linearGradient>
                        <linearGradient id={`screenGrad${idx}`} x1="0%" y1="0%" x2="100%" y2="100%">
                          <stop offset="0%" stopColor={idx===0?"#1e3a5f":"#1a2f4a"} />
                          <stop offset="100%" stopColor={idx===0?"#0d1f3c":"#0a1628"} />
                        </linearGradient>
                        <linearGradient id={`bodyGrad${idx}`} x1="0%" y1="0%" x2="0%" y2="100%">
                          <stop offset="0%" stopColor="#2d3748" />
                          <stop offset="100%" stopColor="#1a202c" />
                        </linearGradient>
                        <filter id={`glow${idx}`}>
                          <feGaussianBlur stdDeviation="3" result="coloredBlur"/>
                          <feMerge><feMergeNode in="coloredBlur"/><feMergeNode in="SourceGraphic"/></feMerge>
                        </filter>
                      </defs>

                      {/* BG */}
                      <rect width="420" height="260" fill={`url(#bgGrad${idx})`} />

                      {/* Decorative circles */}
                      <circle cx="370" cy="40"  r="60" fill="rgba(255,255,255,0.02)" />
                      <circle cx="50"  cy="220" r="80" fill="rgba(255,255,255,0.02)" />
                      <circle cx="210" cy="130" r="120" fill="rgba(255,255,255,0.015)" />

                      {/* Laptop body */}
                      <rect x="90" y="155" width="240" height="12" rx="3" fill={`url(#bodyGrad${idx})`} />
                      <rect x="75" y="164" width="270" height="6"  rx="2" fill="#111827" />
                      <ellipse cx="210" cy="170" rx="18" ry="2.5" fill="#1f2937" />

                      {/* Screen outer bezel */}
                      <rect x="100" y="48" width="220" height="112" rx="6" fill="#111827" />

                      {/* Screen inner */}
                      <rect x="106" y="53" width="208" height="100" rx="3" fill={`url(#screenGrad${idx})`} />

                      {/* Screen content — fake UI */}
                      {/* Top bar */}
                      <rect x="112" y="58" width="196" height="14" rx="2" fill="rgba(255,255,255,0.07)" />
                      <circle cx="120" cy="65" r="3" fill="rgba(239,68,68,0.7)" />
                      <circle cx="130" cy="65" r="3" fill="rgba(234,179,8,0.7)" />
                      <circle cx="140" cy="65" r="3" fill="rgba(34,197,94,0.7)" />
                      <rect x="152" y="62" width="90" height="6" rx="2" fill="rgba(255,255,255,0.12)" />

                      {/* Sidebar */}
                      <rect x="112" y="76" width="38" height="72" rx="2" fill="rgba(255,255,255,0.04)" />
                      <rect x="118" y="82" width="26" height="3" rx="1" fill="rgba(255,255,255,0.2)" />
                      <rect x="118" y="90" width="20" height="3" rx="1" fill="rgba(255,255,255,0.12)" />
                      <rect x="118" y="98" width="23" height="3" rx="1" fill="rgba(255,255,255,0.12)" />
                      <rect x="118" y="106" width="18" height="3" rx="1" fill="rgba(255,255,255,0.12)" />
                      <rect x="118" y="114" width="22" height="3" rx="1" fill="rgba(255,255,255,0.12)" />
                      <rect x="118" y="122" width="20" height="3" rx="1" fill="rgba(255,255,255,0.12)" />
                      <rect x="118" y="130" width="16" height="3" rx="1" fill="rgba(255,255,255,0.12)" />

                      {/* Main content area */}
                      <rect x="154" y="76" width="154" height="10" rx="2" fill="rgba(255,255,255,0.08)" />
                      {/* Cards */}
                      <rect x="154" y="91"  width="46" height="28" rx="3" fill="rgba(37,99,235,0.3)"  stroke="rgba(37,99,235,0.5)"  strokeWidth="0.5" />
                      <rect x="206" y="91"  width="46" height="28" rx="3" fill="rgba(16,185,129,0.25)" stroke="rgba(16,185,129,0.4)" strokeWidth="0.5" />
                      <rect x="258" y="91"  width="46" height="28" rx="3" fill="rgba(245,158,11,0.25)" stroke="rgba(245,158,11,0.4)" strokeWidth="0.5" />
                      {/* Bar chart */}
                      <rect x="154" y="125" width="150" height="18" rx="2" fill="rgba(255,255,255,0.04)" />
                      <rect x="158" y="130" width="18" height="10" rx="1" fill="rgba(37,99,235,0.6)"  />
                      <rect x="180" y="127" width="18" height="13" rx="1" fill="rgba(37,99,235,0.8)"  />
                      <rect x="202" y="132" width="18" height="8"  rx="1" fill="rgba(37,99,235,0.5)"  />
                      <rect x="224" y="128" width="18" height="12" rx="1" fill="rgba(37,99,235,0.7)"  />
                      <rect x="246" y="130" width="18" height="10" rx="1" fill="rgba(37,99,235,0.55)" />
                      <rect x="268" y="126" width="18" height="14" rx="1" fill="rgba(37,99,235,0.9)" filter={`url(#glow${idx})`} />

                      {/* Glowing accent line */}
                      <line x1="106" y1="148" x2="314" y2="148" stroke={idx===0?"rgba(99,102,241,0.4)":"rgba(56,189,248,0.4)"} strokeWidth="0.5" />

                      {/* Brand/model label */}
                      <rect x="140" y="157" width="140" height="1.5" rx="1" fill="rgba(255,255,255,0.08)" />

                      {/* Keyboard hint */}
                      {[0,1,2,3,4,5,6,7,8,9].map(k=>(
                        <rect key={k} x={97+k*24} y={167} width="18" height="5" rx="1.5" fill="rgba(255,255,255,0.06)" />
                      ))}

                      {/* Corner badge */}
                      <rect x="340" y="196" width="64" height="22" rx="4" fill={idx===0?"rgba(37,99,235,0.85)":"rgba(16,185,129,0.85)"} />
                      <text x="372" y="211" textAnchor="middle" fontSize="9" fontWeight="600" fill="white" fontFamily="sans-serif">
                        {idx===0?"DEVICE A":"DEVICE B"}
                      </text>
                    </svg>
                  </div>
                </div>
                <div className="crp-device-info">
                  <div className="crp-device-name">{d.model}</div>
                  <div className="crp-device-price-row">
                    {price && <span className="crp-device-price">${price.toLocaleString()}</span>}
                  </div>
                  <div className="crp-device-scores-row">
                    <div className="crp-device-score-item">
                      <span className="crp-score-label">Overall Score</span>
                      <span className="crp-score-val" style={{color: overallColor}}>{d.final_score}/100</span>
                    </div>
                    <div className="crp-device-score-item">
                      <span className="crp-score-label">Value Score</span>
                      <span className="crp-score-val" style={{color: valueColor}}>{valueScore}/100</span>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Core Comparison Table */}
        <div className="crp-table-card">
          <div className="crp-table-header-block">
            <div className="crp-table-title">Comparison Results</div>
            <div className="crp-table-sub">Detailed performance comparison across key metrics</div>
          </div>
          <table className="crp-table">
            <thead>
              <tr>
                <th className="crp-th crp-th-cat">Category</th>
                <th className="crp-th crp-th-a">Device A</th>
                <th className="crp-th crp-th-b">Device B</th>
                <th className="crp-th crp-th-w">Winner</th>
              </tr>
            </thead>
            <tbody>
              {coreMetrics.map((m) => {
                const aWins = m.scoreA >= m.scoreB;
                const diff  = Math.abs(m.scoreA - m.scoreB);
                return (
                  <tr key={m.label} className="crp-tr">
                    <td className="crp-td crp-td-cat">{m.label}</td>
                    <td className="crp-td">
                      <div className="crp-score-cell">
                        <span className={aWins && diff > 0 ? "crp-score-bold" : "crp-score-dim"}>{m.scoreA}/100</span>
                        {aWins && diff > 0 && <span className="crp-trophy">🏆</span>}
                      </div>
                    </td>
                    <td className="crp-td">
                      <div className="crp-score-cell">
                        <span className={!aWins && diff > 0 ? "crp-score-bold" : "crp-score-dim"}>{m.scoreB}/100</span>
                        {!aWins && diff > 0 && <span className="crp-trophy">🏆</span>}
                      </div>
                    </td>
                    <td className="crp-td">
                      {diff > 0 && (
                        <span className={`crp-diff-badge ${aWins ? "crp-badge-a" : "crp-badge-b"}`}>+{diff}%</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Use Case Analysis */}
        {useCaseMetrics.length > 0 && (
          <div className="crp-usecase-section">
            <div className="crp-usecase-title">Use Case Analysis</div>
            <div className="crp-usecase-grid">
              {useCaseMetrics.map((m) => {
                const aWins = m.scoreA >= m.scoreB;
                return (
                  <div key={m.label} className="crp-usecase-card">
                    <div className="crp-usecase-card-header">
                      <span className="crp-usecase-icon">{m.icon}</span>
                      <span className="crp-usecase-label">{m.label}</span>
                      <span className={`crp-usecase-winner-badge ${aWins ? "crp-uw-a" : "crp-uw-b"}`}>
                        {aWins ? "Device A Wins" : "Device B Wins"}
                      </span>
                    </div>
                    <div className="crp-usecase-scores">
                      <div className="crp-usecase-device-row">
                        <span className="crp-usecase-device-name">{a.model}</span>
                        <ScoreBar score={m.scoreA} winner={aWins} />
                      </div>
                      {m.analysisA && <p className="crp-usecase-analysis">{m.analysisA}</p>}
                      <div className="crp-usecase-divider" />
                      <div className="crp-usecase-device-row">
                        <span className="crp-usecase-device-name">{b.model}</span>
                        <ScoreBar score={m.scoreB} winner={!aWins} />
                      </div>
                      {m.analysisB && <p className="crp-usecase-analysis">{m.analysisB}</p>}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Recommendation */}
        <div className="crp-rec-card">
          <div className="crp-rec-top">
            <span className="crp-rec-trophy">🏆</span>
            <span className="crp-rec-label">Recommendation</span>
          </div>
          <div className="crp-rec-body">
            <div className="crp-rec-winner">{winnerName} Wins!</div>
            <div className="crp-rec-reason">{winnerReason}</div>
            <div className="crp-rec-score-badge">Overall Score: {winnerScore}/100</div>
          </div>
        </div>

        {/* Pros & Cons */}
        <div className="crp-proscons-row">
          {[{d: a, pros: prosA, cons: consA}, {d: b, pros: prosB, cons: consB}].map(({d, pros, cons}) => (
            <div key={d.model} className="crp-proscons-card">
              <div className="crp-proscons-title">{d.model}</div>

              <div className="crp-pros-label">Pros</div>
              {pros.map((p, i) => (
                <div key={i} className="crp-pro-item">
                  <span className="crp-pro-check">✓</span>
                  <span>{p}</span>
                </div>
              ))}

              <div className="crp-cons-label">Cons</div>
              {cons.map((c, i) => (
                <div key={i} className="crp-con-item">
                  <span className="crp-con-x">✕</span>
                  <span>{c}</span>
                </div>
              ))}
            </div>
          ))}
        </div>

        {/* Reset */}
        <button className="crp-reset-btn" onClick={onReset}>Compare Different Devices</button>

      </div>
    </div>
  );
};

export default ComparisonResultPage;