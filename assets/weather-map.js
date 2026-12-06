(() => {
  const LIVE_DATA = clUrl('./weathergrid/gfs_tw_weather_browser.json');
  const LIVE_QC = clUrl('./weathergrid/gfs_tw_weather_qc.json');
  const LIVE_ICON_DATA = clUrl('./weathergrid/icon_tw_cloud_browser.json');
  const LIVE_ICON_QC = clUrl('./weathergrid/icon_tw_cloud_qc.json');
  const LIVE_CWA_DATA = clUrl('./weathergrid/cwa_wrf3_tw_weather_browser.json');
  const LIVE_CWA_QC = clUrl('./weathergrid/cwa_wrf3_tw_weather_qc.json');
  const LIVE_JMA_DATA = clUrl('./weathergrid/jma_msm_tw_cloud_browser.json');
  const LIVE_JMA_QC = clUrl('./weathergrid/jma_msm_tw_cloud_qc.json');
  const LIVE_HIMAWARI_DATA = clUrl('./weathergrid/himawari9_tw_cloud_browser.json');
  const LIVE_HIMAWARI_QC = clUrl('./weathergrid/himawari9_tw_cloud_qc.json');
  const LIVE_CAMS_DATA = clUrl('./weathergrid/cams_global_tw_aod_browser.json');
  const LIVE_CAMS_QC = clUrl('./weathergrid/cams_global_tw_aod_qc.json');
  const LIVE_VIIRS_DATA = clUrl('./weathergrid/viirs_nightlights_tw_browser.json');
  const LIVE_VIIRS_QC = clUrl('./weathergrid/viirs_nightlights_tw_qc.json');
  const LIVE_COVERAGE = clUrl('./weathergrid/weathergrid_coverage_browser.json');
  const FALLBACK_DATA = './weathergrid_sample.json';
  const FALLBACK_COVERAGE = './weathergrid_coverage_sample.json';
  // CL-UI-109 (P2-3): unpkg CDN 依賴本地化 — maplibre-gl 6.11.2 vendor 進 repo
  // （assets/vendor/，含 maplibre-gl-shared.mjs 分塊），不再依賴第三方 CDN 單點。
  // 動態 import 的相對路徑以 document.baseURI 錨定（classic script 的 import()
  // 會相對 script URL 解析，頁根相對路徑 assets/vendor/ 兩種解析都落在同一處）。
  const MAPLIBRE_MODULE = new URL('assets/vendor/maplibre-gl.mjs', document.baseURI).href;
  const BASEMAP_STYLE = 'https://tiles.openfreemap.org/styles/liberty';
  // ===== CL-UI-114 / CL-UI-117: 底圖方案 C（Windy 風格）設為預設 =====
  // 方案 A：OpenFreeMap fiord（深色）底圖 + AWS Terrarium DEM hillshade 層，
  //   URL ?wgBasemapDark=1 額外啟用（已含於方案 C 預設）。hillshade 參數針對
  //   深色底圖調校：
  //   illumination 315°（西北光，山脊向光面亮、背光面暗）、exaggeration 0.55、
  //   highlight 半透明白（深色下山脊可辨）、shadow 深色不遮雲層（hillshade 層
  //   在 symbol 之下、雲層 canvas 之上層級不受影響——雲層畫在 map 容器上方的
  //   2D canvas，hillshade 只是底圖內圖層）。
  // 方案 B：現行亮色底圖（liberty）+ CSS 暗化濾鏡 brightness(.55)/saturate(.75)，
  //   URL ?wgBasemapDim=1 啟用。濾鏡只作用於底圖容器，不影響雲層 canvas。
  // 方案 C（Windy 風格，owner 貼圖指定；CL-UI-117 起設為預設）：fiord 深色底圖 +
  //   landcover/landuse 深綠 tint（植被色陸地）+ 同方案 A 的 Terrarium hillshade
  //   （地形光影，台灣立體清晰）+ 雲層 canvas 維持白灰（不套濾鏡，雲對比最突出）。
  //   ?wgBasemapWindy=1 保留（等效於預設）；?wgBasemapLight=1 為逃生口，
  //   回到 liberty 亮色底圖（無 hillshade、無 tint、無濾鏡）。
  const CLUI114_DARK_STYLE = 'https://tiles.openfreemap.org/styles/fiord';
  const CLUI114_TERRARIUM_TILES = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png';
  const CLUI114_FLAGS = (() => {
    try {
      const q = new URLSearchParams(window.location.search);
      return {
        light: q.get('wgBasemapLight') === '1',
        dark: q.get('wgBasemapDark') === '1',
        dim: q.get('wgBasemapDim') === '1',
        windy: q.get('wgBasemapLight') !== '1'
      };
    } catch (_) { return { light: false, dark: false, dim: false, windy: true }; }
  })();
  // 方案 A：加入 raster-dem source + hillshade 圖層。插入在第一個 symbol
  // （label）圖層之前，讓地名標籤維持在最上層；找不到 symbol 圖層則附加到頂。
  function clui114ApplyHillshade(map){
    if (map.getSource('clui114-terrarium')) return;
    map.addSource('clui114-terrarium', {
      type: 'raster-dem',
      tiles: [CLUI114_TERRARIUM_TILES],
      encoding: 'terrarium',
      tileSize: 256,
      maxzoom: 13
    });
    const layers = (map.getStyle() && map.getStyle().layers) || [];
    const firstSymbol = layers.find((l) => l && l.type === 'symbol');
    const layer = {
      id: 'clui114-hillshade',
      type: 'hillshade',
      source: 'clui114-terrarium',
      layout: { visibility: 'visible' },
      paint: {
        'hillshade-illumination-direction': 315,
        'hillshade-exaggeration': 0.55,
        'hillshade-highlight-color': 'rgba(255,255,255,0.42)',
        'hillshade-shadow-color': 'rgba(8,14,24,0.85)',
        'hillshade-accent-color': 'rgba(30,44,66,0.55)'
      }
    };
    if (firstSymbol && firstSymbol.id) map.addLayer(layer, firstSymbol.id);
    else map.addLayer(layer);
  }
  // 方案 C：Windy 風格 land tint —— fiord 的 OpenMapTiles landcover/landuse
  //   層調深綠（植被色），海調深藍，讓陸地/海岸線與白灰雲形成最強色相分離。
  //   冪等：background 已是目標色即跳過；逐一 setPaintProperty（圖層缺席或
  //   樣式不同時 try/catch 略過，不擋其他方案）。
  const CLUI114_WINDY_TINT = {
    background: '#1C3B2A',
    water: '#152A45',
    landcover_wood: '#205232',
    park: '#1E4A2F',
    landuse_residential: '#25382C'
  };
  function clui114ApplyLandTint(map){
    const bg = map.getLayer && map.getLayer('background');
    if (!bg) return;
    if (map.getPaintProperty('background', 'background-color') === CLUI114_WINDY_TINT.background) return;
    for (const [id, color] of Object.entries(CLUI114_WINDY_TINT)){
      try {
        if (!map.getLayer(id)) continue;
        if (id === 'background') map.setPaintProperty(id, 'background-color', color);
        else map.setPaintProperty(id, 'fill-color', color);
      } catch (_) { /* layer missing in this style variant — skip */ }
    }
  }
  // 方案 A+B+C 共用入口（load/styledata 後重入皆冪等）：改寫底圖樣式、疊
  // hillshade、套深綠 land tint、套暗化濾鏡。CL-UI-117 起：預設＝方案 C；
  // ?wgBasemapLight=1 逃生口直接 return（亮色 liberty、無 hillshade/tint/濾鏡）。
  function clui114ApplyBasemapAB(map){
    if (CLUI114_FLAGS.light) return;
    if (CLUI114_FLAGS.dark||CLUI114_FLAGS.windy) clui114ApplyHillshade(map);
    if (CLUI114_FLAGS.windy) clui114ApplyLandTint(map);
    if (CLUI114_FLAGS.dim){
      const c = map.getContainer();
      if (c) c.style.filter = 'brightness(0.55) saturate(0.75)';
    }
  }
  // ===== CL-UI-37: language context carried across pages =====
  // URL ?lang= wins over localStorage (same precedence as assets/app.js
  // CL-UI-35); the resolved value is written back to the shared
  // 'chaselights_lang' key so index <-> weather-map round trips keep the
  // language. zh-TW literals stay in the code as the source of truth:
  // wmT() maps the exact zh-TW string to en/ja and falls back to the
  // literal itself (honest degradation instead of a missing label).
  const WM_LANGS=['zh-TW','en','ja'];
  function wmResolveLang(){
    try{
      const urlLang=new URLSearchParams(location.search).get('lang');
      if(WM_LANGS.includes(urlLang)){
        localStorage.setItem('chaselights_lang',urlLang);
        return urlLang;
      }
      const stored=localStorage.getItem('chaselights_lang');
      if(WM_LANGS.includes(stored)) return stored;
    }catch{}
    return 'zh-TW';
  }
  const WM_LANG=wmResolveLang();
  try{document.documentElement.lang=WM_LANG;}catch{}
  function wmT(s,vars){
    const m=WM_I18N[WM_LANG];
    let out=(m&&Object.prototype.hasOwnProperty.call(m,s))?m[s]:s;
    if(vars)for(const k in vars)out=out.split('{'+k+'}').join(String(vars[k]));
    return out;
  }
  window.__weatherGridLang=()=>WM_LANG;
  // CL-I18N-12B: expose the resolver so the i18n test (and any host page) can
  // prove a key resolves without re-implementing the table.
  window.__weatherGridT=(s,vars)=>wmT(s,vars);


  const WM_STATIC={
    'zh-TW':{
      nav_cards:'卡片',nav_weathermap:'天氣圖',nav_more_tools:'更多工具 ▾',nav_genre_eval:'題材評估',nav_field_intake:'實拍驗證',nav_my:'我的',
      wm_subtitle:'可切換 Himawari-9 衛星觀測、JMA MSM / CWA WRF / ICON / GFS 預報，以及 CAMS 攝影環境圖層 · 各來源保留自己的語意、範圍與時間',
      wm_source_loading:'載入中…',wm_source_mobile_loading:'資料載入中…',
      wm_info_long:'資料說明',wm_info_short:'資料',
      wm_model_caption:'進階 · 資料來源',wm_model_auto:'自動預報',wm_model_himawari:'觀測 · Himawari-9 2 km',wm_model_cams:'CAMS Global · 霧霾',
      wm_layer_caption:'攝影圖層',wm_opacity_caption:'圖層顯示強度',
      wm_spot_caption:'景點',wm_spot_all:'全部景點',wm_opp_caption:'題材',wm_opp_placeholder:'先選景點',
      wm_basemap_loading:'底圖載入中…',
      wm_reset_aria:'回到地區預設視角',wm_reset_text:'重設視角',
      wm_locate_aria:'把地圖畫面中心定位到所選景點',wm_locate_text:'定位景點',
      wm_time_label:'預報時間',wm_time_play:'播放',
      wm_layer_panel:'目前圖層',wm_details:'詳細',wm_qc_pending:'資料品質 · 等待',
      wm_wv_toggle:'在其他圖層疊加 10 m 風向箭頭',
      wm_wv_note:'「10 m 風場」會固定同時顯示風速色階與風向箭頭；箭頭指向風的移動方向，風向數值仍採氣象「來向」。此開關只控制是否在其他圖層額外疊加風向箭頭。',
      wm_wp_toggle:'風向粒子流線動畫',
      wm_wp_note:'以單一來源 u/v 風向量場驅動粒子沿風移動並留下淡色拖尾（實驗功能）。u/v 風場 sidecar 僅在開啟粒子時另行下載；載入失敗時誠實退回無粒子層。僅在風向圖層上可開啟；離開圖層或切換來源時動畫自動停止以節省電力。預設關閉，手機自動降低密度。',
      wm_qc_label:'資料品質詳細資訊',wm_qc_waiting:'等待 QC 資料…',
      wm_spot_panel:'選取景點',wm_spot_none:'尚未選取',
      wm_coverage_panel:'題材範圍',wm_coverage_placeholder:'先選景點與題材。',
      wm_dialog_title:'資料與模型說明',wm_dialog_close:'關閉資料說明',
      wm_dialog_p1:'目前已加入 Himawari-9 衛星觀測，以及 JMA MSM 5 km、CWA WRF 3 km、ICON Global 與 GFS 預報。「自動預報」採攝影優先、依圖層與有效時間選擇可用來源：優先使用可提供該圖層的區域模型，再以全球模型備援；Himawari-9 不會被自動混入預報模式。CWA M-A0064 實際 GRIB 驗證未發現原生低／中／高雲量，因此不以壓力層相對濕度冒充雲量。',
      wm_dialog_p2:'CAMS Global 提供 AOD 550 nm 與 PM2.5 攝影環境圖層，資料經 Open-Meteo Air Quality API 取得。CAMS Global 原生約 45 km / 3 小時、約每 12 小時更新；WeatherGrid 的 0.4° 顯示格是取樣／呈現網格，不代表提高原生解析度。AOD 是整層大氣的氣膠光學厚度；PM2.5 是近地面細懸浮微粒質量濃度，兩者物理意義不同，也不會單獨被當成霧。',
      wm_dialog_p3:'Himawari-9 提供衛星雲遮罩與雲頂高度實況。這些是觀測／反演資料，不會標示成預報低／中／高雲百分比；雲頂高度缺值也不會被當成 0 m。',
      wm_dialog_p4:'JMA MSM 官方原生範圍從 22.4°N、120°E 起；目前 HTTP transport 為避開邊界座標拒絕，瀏覽資料從 22.45°N、120.0625°E 起。台灣最南端及西側離島因此不在目前 JMA 瀏覽圖層內；切換模型時地圖會使用 JMA 自己的實際資料邊界。',
      wm_dialog_p5:'台灣地區的顯示範圍對齊中央氣象署官方衛星雲圖（約 105–145°E、5–40°N，西太平洋）。GFS 0.25° 為主源時整個範圍用同一份預報全幅渲染，不會出現接合縫；ICON 與 CAMS 亦提供同範圍的全幅選項。切到區域高解析模型（CWA WRF 3 km、JMA MSM、Himawari-9）時，只在該模型自己的涵蓋範圍內繪製，範圍外誠實留白，不代表晴朗。',
      wm_dialog_p6:'每個來源使用自己的資料邊界、網格解析度與時間語義；Himawari-9 為單張最新觀測，其餘模型為預報時間軸。衛星觀測採最近鄰呈現；預報的畫面內插只改善顯示連續性，不增加原始資料的真實解析度。',
      wm_dialog_p7:'底圖採 MapLibre + OpenFreeMap；若外部底圖無法載入，WeatherGrid 會自動退回既有 Canvas 經緯網格，不影響 GFS 圖層與景點取樣。',
      wm_cov_outline:'顯示目前資料來源範圍（預設關閉）',
      wm_side_title:'景點列表',
      wm_offline_badge:'📴 離線 · 上次資料 {t}',
      wm_layer_unavailable:'此地區目前資料源未提供此圖層',
      wm_cov_ok:'✓ 已驗證',wm_cov_soft:'○ 暫行',wm_cov_off:'△ 待研究',
      wm_detail_btn:'詳情',wm_remind_btn:'🔔 提醒',wm_mini_locate:'📍 定位',
      wm_fcst_btn:'🌦️ 天氣預報',wm_eval_btn:'🌗 題材評估',wm_close_btn:'關閉',
      wm_cov_section:'題材 coverage',wm_camera_section:'拍攝位置（coverage 機位）',
      wm_cov_none:'此景點尚未建立題材 coverage。',
      wm_no_camera_zones:'此景點尚未建立拍攝位置（機位）資料。',
      wm_no_data_short:'無資料',
      wm_day_today:'今天',wm_day_tomorrow:'明天',wm_day_after:'後天',
      wm_band_ok:'此時刻有可繪資料',wm_band_no:'此時刻目前資料源無此圖層',
      wm_tl_now:'目前所選',
      wm_sheet_search:'搜尋名稱或編號',
      wm_sheet_close_aria:'關閉列表',
      wm_dim_hint:'地圖已收成預覽 · 點此返回',
      wm_sheet_sort:'排序 依可拍%',
      wm_sheet_n:'{n} 筆',
      wm_layer_sheet_close_aria:'關閉圖層選單',
      wm_nav_aria:'全站導覽',wm_ctl_aria:'攝影圖層快速切換',wm_side_aria:'景點列表',
      wm_region_aria:'地區切換',wm_opacity_aria:'圖層顯示強度',wm_time_aria:'資料時間控制',
      wm_grab_title:'下拉收起',wm_modal_close_aria:'關閉'
    },
    'en':{
      nav_cards:'Cards',nav_weathermap:'Weather map',nav_more_tools:'More tools ▾',nav_genre_eval:'Genre assessment',nav_field_intake:'Field check',nav_my:'My Library',
      wm_subtitle:'Switch between Himawari-9 satellite observations, JMA MSM / CWA WRF / ICON / GFS forecasts, and CAMS photography-environment layers · each source keeps its own semantics, coverage and timing',
      wm_source_loading:'Loading…',wm_source_mobile_loading:'Loading data…',
      wm_info_long:'Data notes',wm_info_short:'Data',
      wm_model_caption:'Advanced · Data source',wm_model_auto:'Auto forecast',wm_model_himawari:'Observed · Himawari-9 2 km',wm_model_cams:'CAMS Global · Haze',
      wm_layer_caption:'Photography layers',wm_opacity_caption:'Layer display strength',
      wm_spot_caption:'Spot',wm_spot_all:'All spots',wm_opp_caption:'Subject',wm_opp_placeholder:'Pick a spot first',
      wm_basemap_loading:'Loading basemap…',
      wm_reset_aria:"Reset to the region's opening view",wm_reset_text:'Reset view',
      wm_locate_aria:'Center the map view on the selected spot',wm_locate_text:'Locate spot',
      wm_time_label:'Forecast time',wm_time_play:'Play',
      wm_layer_panel:'Current layer',wm_details:'Details',wm_qc_pending:'Data quality · waiting',
      wm_wv_toggle:'Overlay 10 m wind-direction arrows on other layers',
      wm_wv_note:'"10 m wind" always shows the wind-speed color scale together with direction arrows; arrows point where the wind is moving while the direction value keeps the meteorological "coming from" convention. This toggle only controls whether direction arrows are additionally overlaid on other layers.',
      wm_wp_toggle:'Wind-direction particle flow animation',
      wm_wp_note:'Particles move along the wind and leave faint trails, driven by a single-source u/v vector field (experimental). The u/v wind sidecar is downloaded separately only when particles are on; on load failure it honestly falls back to no particle layer. It can be enabled only on wind-direction layers; the animation stops automatically when leaving the layer or switching sources to save power. Off by default; density is reduced automatically on mobile.',
      wm_qc_label:'Data quality details',wm_qc_waiting:'Waiting for QC data…',
      wm_spot_panel:'Selected spot',wm_spot_none:'Not selected',
      wm_coverage_panel:'Subject coverage',wm_coverage_placeholder:'Pick a spot and a subject first.',
      wm_dialog_title:'Data & model notes',wm_dialog_close:'Close data notes',
      wm_dialog_p1:'Currently included: Himawari-9 satellite observations plus JMA MSM 5 km, CWA WRF 3 km, ICON Global and GFS forecasts. "Auto forecast" is photography-first: it picks an available source by layer and valid time — a regional model that provides the layer first, with a global model as fallback; Himawari-9 is never blended into forecast mode automatically. GRIB verification of CWA M-A0064 found no native low/mid/high cloud fields, so pressure-level relative humidity is not passed off as cloud cover.',
      wm_dialog_p2:'CAMS Global provides the AOD 550 nm and PM2.5 photography-environment layers; data comes via the Open-Meteo Air Quality API. CAMS Global is natively about 45 km / 3-hourly, refreshed about every 12 hours; WeatherGrid\'s 0.4° display cells are a sampling/presentation grid and do not imply higher native resolution. AOD is the column aerosol optical depth; PM2.5 is the near-surface fine particulate mass concentration. The two have different physical meanings and neither is treated alone as fog.',
      wm_dialog_p3:'Himawari-9 provides the satellite cloud mask and cloud-top height nowcasts. These are observation/retrieval data and are never labelled as forecast low/mid/high cloud percentages; missing cloud-top height is never treated as 0 m.',
      wm_dialog_p4:'JMA MSM\'s official native domain starts at 22.4°N, 120°E; the current HTTP transport starts the browsable data at 22.45°N, 120.0625°E to avoid boundary-coordinate rejection. Taiwan\'s southern tip and western offshore islands are therefore outside the current JMA browsing layers; when switching models the map uses JMA\'s own actual data boundary.',
      wm_dialog_p5:'The Taiwan display range aligns with the Central Weather Administration\'s official satellite imagery (about 105–145°E, 5–40°N, western Pacific). With GFS 0.25° as the main source the whole range is rendered from one forecast full-frame with no stitching seams; ICON and CAMS also offer same-range full-frame options. When switching to regional high-resolution models (CWA WRF 3 km, JMA MSM, Himawari-9), rendering stays inside that model\'s own coverage and the outside is honestly blank — it does not mean clear.',
      wm_dialog_p6:'Each source keeps its own data boundary, grid resolution and time semantics; Himawari-9 is a single latest observation while the other models are forecast timelines. Satellite observations use nearest-neighbor presentation; forecast display interpolation only improves visual continuity and does not add real resolution to the underlying data.',
      wm_dialog_p7:'The basemap uses MapLibre + OpenFreeMap; if the external basemap cannot load, WeatherGrid automatically falls back to the existing Canvas lat/lon grid without affecting GFS layers or spot sampling.',
      wm_cov_outline:'Show the current data-source coverage box (off by default)',
      wm_side_title:'Places',
      wm_offline_badge:'📴 Offline · last data {t}',
      wm_layer_unavailable:'Not offered by the current sources in this region',
      wm_cov_ok:'✓ Verified',wm_cov_soft:'○ Provisional',wm_cov_off:'△ Needs research',
      wm_detail_btn:'Detail',wm_remind_btn:'🔔 Remind',wm_mini_locate:'📍 Locate',
      wm_fcst_btn:'🌦️ Forecast',wm_eval_btn:'🌗 Genre eval',wm_close_btn:'Close',
      wm_cov_section:'Subject coverage',wm_camera_section:'Camera positions (coverage)',
      wm_cov_none:'No subject coverage registered for this spot yet.',
      wm_no_camera_zones:'No camera positions registered for this spot yet.',
      wm_no_data_short:'no data',
      wm_day_today:'Today',wm_day_tomorrow:'Tomorrow',wm_day_after:'Day after',
      wm_band_ok:'Data available at this time',wm_band_no:'No data for this layer at this time',
      wm_tl_now:'Selected',
      wm_sheet_search:'Search name or code',
      wm_sheet_close_aria:'Close list',
      wm_dim_hint:'Map shrunk to preview · tap to restore',
      wm_sheet_sort:'Sort by shootable %',
      wm_sheet_n:'{n} places',
      wm_layer_sheet_close_aria:'Close layer menu',
      wm_nav_aria:'Site navigation',wm_ctl_aria:'Quick photography-layer switch',wm_side_aria:'Places list',
      wm_region_aria:'Region switch',wm_opacity_aria:'Layer display strength',wm_time_aria:'Data time controls',
      wm_grab_title:'Drag down to collapse',wm_modal_close_aria:'Close'
    },
    'ja':{
      nav_cards:'カード',nav_weathermap:'天気マップ',nav_more_tools:'その他のツール ▾',nav_genre_eval:'題材評価',nav_field_intake:'実写検証',nav_my:'マイライブラリ',
      wm_subtitle:'Himawari-9 衛星観測、JMA MSM / CWA WRF / ICON / GFS 予報、CAMS 撮影環境レイヤーを切り替えられます · 各ソースは独自の語義・範囲・時間を保持します',
      wm_source_loading:'読み込み中…',wm_source_mobile_loading:'データを読み込み中…',
      wm_info_long:'データ説明',wm_info_short:'データ',
      wm_model_caption:'詳細 · データソース',wm_model_auto:'自動予報',wm_model_himawari:'観測 · Himawari-9 2 km',wm_model_cams:'CAMS Global · ヘイズ',
      wm_layer_caption:'撮影レイヤー',wm_opacity_caption:'レイヤー表示強度',
      wm_spot_caption:'スポット',wm_spot_all:'全スポット',wm_opp_caption:'題材',wm_opp_placeholder:'先にスポットを選択',
      wm_basemap_loading:'背景地図を読み込み中…',
      wm_reset_aria:'地域の初期表示に戻る',wm_reset_text:'視点をリセット',
      wm_locate_aria:'選択した撮影地を画面中心に移動',wm_locate_text:'撮影地へ移動',
      wm_time_label:'予報時刻',wm_time_play:'再生',
      wm_layer_panel:'現在のレイヤー',wm_details:'詳細',wm_qc_pending:'データ品質 · 待機中',
      wm_wv_toggle:'他のレイヤーに 10 m 風向矢印を重ねる',
      wm_wv_note:'「10 m 風」は風速のカラースケールと風向矢印を常に同時に表示します。矢印は風の移動方向を指し、風向の数値は気象の「来向」表記のままです。このスイッチは、他のレイヤーに風向矢印を追加で重ねるかどうかだけを制御します。',
      wm_wp_toggle:'風向パーティクル流線アニメーション',
      wm_wp_note:'単一ソースの u/v ベクトル場で粒子を風に沿って動かし、淡いトレイルを残します（実験機能）。u/v 風 sidecar は粒子を有効にした時だけ別途取得し、読み込み失敗時は正直に粒子なしへ戻ります。風向レイヤーでのみ有効化でき、レイヤーを離れるかソースを切替えると節電のため自動停止します。既定はオフで、モバイルでは密度を自動的に下げます。',
      wm_qc_label:'データ品質の詳細',wm_qc_waiting:'QC データを待機中…',
      wm_spot_panel:'選択したスポット',wm_spot_none:'未選択',
      wm_coverage_panel:'題材カバレッジ',wm_coverage_placeholder:'先にスポットと題材を選択。',
      wm_dialog_title:'データとモデルの説明',wm_dialog_close:'データ説明を閉じる',
      wm_dialog_p1:'現在、Himawari-9 衛星観測と JMA MSM 5 km・CWA WRF 3 km・ICON Global・GFS 予報を収録。「自動予報」は撮影優先で、レイヤーと有効時刻ごとに利用可能なソースを選びます。そのレイヤーを提供できる地域モデルを優先し、全球モデルが予備です。Himawari-9 が予報モードへ自動的に混入されることはありません。CWA M-A0064 の GRIB 実検証ではネイティブの下層／中層／上層雲量が見つからなかったため、気圧面の相対湿度を雲量の代わりには使いません。',
      wm_dialog_p2:'CAMS Global は AOD 550 nm と PM2.5 の撮影環境レイヤーを提供します。データは Open-Meteo Air Quality API 経由。CAMS Global はネイティブ約 45 km／3 時間で、約 12 時間ごとに更新。WeatherGrid の 0.4° 表示セルはサンプリング／表示グリッドであり、ネイティブ解像度が上がることを意味しません。AOD は気柱全体のエアロゾル光学厚、PM2.5 は地表近くの微粒子質量濃度で、物理的意味が異なり、単独では霧として扱いません。',
      wm_dialog_p3:'Himawari-9 は衛星雲マスクと雲頂高度の実況を提供します。これらは観測／反演データで、予報の下層／中層／上層雲パーセントとしては表示されません。雲頂高度の欠損が 0 m として扱われることもありません。',
      wm_dialog_p4:'JMA MSM の公式ネイティブ領域は 22.4°N・120°E から始まります。現在の HTTP transport は境界座標の拒否を避けるため、表示データは 22.45°N・120.0625°E からです。台湾最南端と西側の離島は現在の JMA 表示レイヤーに入りません。モデル切替時、地図は JMA 自身の実際のデータ境界を使用します。',
      wm_dialog_p5:'台湾地域の表示範囲は中央気象署の公式衛星雲図に揃えています（約 105–145°E、5–40°N、西太平洋）。GFS 0.25° が主ソースの場合、範囲全体を同一の予報フルフレームで描画し、継ぎ目は出ません。ICON と CAMS も同範囲のフルフレームを提供します。地域高解像度モデル（CWA WRF 3 km・JMA MSM・Himawari-9）へ切替時は、そのモデル自身のカバー範囲内のみ描画し、範囲外は正直に空白です。晴れを意味しません。',
      wm_dialog_p6:'各ソースは独自のデータ境界・グリッド解像度・時間語意を持ちます。Himawari-9 は単一の最新観測、他のモデルは予報タイムラインです。衛星観測は最近隣表示。予報の表示補間は見た目の連続性を改善するだけで、元データの実解像度は増えません。',
      wm_dialog_p7:'背景地図は MapLibre + OpenFreeMap を使用します。外部の背景地図が読み込めない場合、WeatherGrid は既存の Canvas 経緯度グリッドへ自動的に戻り、GFS レイヤーとスポットサンプリングには影響しません。',
      wm_cov_outline:'現在のデータソース範囲の枠を表示（既定はオフ）',
      wm_side_title:'スポット一覧',
      wm_offline_badge:'📴 オフライン · 前回データ {t}',
      wm_layer_unavailable:'この地域の現在のデータソースでは提供されていません',
      wm_cov_ok:'✓ 検証済み',wm_cov_soft:'○ 暫定',wm_cov_off:'△ 要調査',
      wm_detail_btn:'詳細',wm_remind_btn:'🔔 リマインド',wm_mini_locate:'📍 現在地表示',
      wm_fcst_btn:'🌦️ 天気予報',wm_eval_btn:'🌗 題材評価',wm_close_btn:'閉じる',
      wm_cov_section:'題材カバレッジ',wm_camera_section:'撮影ポジション（カバレッジ機位）',
      wm_cov_none:'このスポットにはまだ題材カバレッジが登録されていません。',
      wm_no_camera_zones:'このスポットにはまだ撮影ポジションが登録されていません。',
      wm_no_data_short:'データなし',
      wm_day_today:'今日',wm_day_tomorrow:'明日',wm_day_after:'明後日',
      wm_band_ok:'この時刻は描画可能なデータあり',wm_band_no:'この時刻はこのレイヤーのデータなし',
      wm_tl_now:'選択中',
      wm_sheet_search:'名前かコードで検索',
      wm_sheet_close_aria:'一覧を閉じる',
      wm_dim_hint:'地図はプレビュー中・タップで戻る',
      wm_sheet_sort:'撮影可能率で並び替え',
      wm_sheet_n:'{n} 件',
      wm_layer_sheet_close_aria:'レイヤーメニューを閉じる',
      wm_nav_aria:'サイト内ナビゲーション',wm_ctl_aria:'撮影レイヤーのクイック切替',wm_side_aria:'スポット一覧',
      wm_region_aria:'地域の切替',wm_opacity_aria:'レイヤー表示強度',wm_time_aria:'データ時刻の操作',
      wm_grab_title:'下にドラッグして閉じる',wm_modal_close_aria:'閉じる'
    }
  };

  const WM_I18N={
    'en':{
    '底圖載入中…':'Loading basemap…'
,
    '此環境不支援 WebGL，地圖無法顯示；請改用支援 WebGL 的瀏覽器。':'This environment has no WebGL, so the map cannot be drawn. Please use a browser with WebGL enabled.'
,
    '底圖逾時 · Canvas fallback':'Basemap timed out · Canvas fallback'
,
    '圖資載入失敗 · Canvas fallback':'Basemap failed to load · Canvas fallback'
,
    '底圖離線 · Canvas fallback':'Basemap offline · Canvas fallback'
,
    '此地區尚無已發布資料源':'No published data source for this region yet'
,
    '資料載入中…':'Loading data…'
,
    'DEMO 範例資料':'DEMO sample data'
,
    '已載入':'Loaded'
,
    'CAMS Global · 霧霾':'CAMS Global · Haze'
,
    'NASA GIBS · 每日夜間燈光':'NASA GIBS · Night lights (daily DNB)'
,
    '自動':'Auto'
,
    '全雲量':'Total cloud'
,
    '低雲':'Low cloud'
,
    '中雲':'Mid cloud'
,
    '高雲':'High cloud'
,
    '衛星雲遮罩':'Satellite cloud mask'
,
    '雲頂高度':'Cloud-top height'
,
    '能見度':'Visibility'
,
    '降雨率':'Rain rate'
,
    '10 m 風場':'10 m wind'
,
    '10 m 風向':'10 m wind direction'
,
    '925 hPa 風場（約 1.2 km 高）':'925 hPa wind (≈1.2 km aloft)'
,
    '925 hPa 風向（約 1.2 km 高）':'925 hPa wind direction (≈1.2 km aloft)'
,
    '850 hPa 風場（約 1.5 km 高）':'850 hPa wind (≈1.5 km aloft)'
,
    '850 hPa 風向（約 1.5 km 高）':'850 hPa wind direction (≈1.5 km aloft)'
,
    '700 hPa 風場（約 3 km 高）':'700 hPa wind (≈3 km aloft)'
,
    '700 hPa 風向（約 3 km 高）':'700 hPa wind direction (≈3 km aloft)'
,
    '925 hPa 氣溫（約 1.2 km 高）':'925 hPa temperature (≈1.2 km aloft)'
,
    '850 hPa 氣溫（約 1.5 km 高）':'850 hPa temperature (≈1.5 km aloft)'
,
    '700 hPa 氣溫（約 3 km 高）':'700 hPa temperature (≈3 km aloft)'
,
    '2 m 氣溫':'2 m temperature'
,
    '2 m 相對濕度':'2 m relative humidity'
,
    '累積降水':'Accumulated precipitation'
,
    '地表淨短波輻射':'Surface net shortwave radiation'
,
    '夜間燈光':'Night lights'
,
    '☁️ 全雲量':'☁️ Total cloud'
,
    '🌫️ 山霧':'🌫️ Mountain fog'
,
    '☁️ 中雲':'☁️ Mid cloud'
,
    '🌤️ 高雲':'🌤️ High cloud'
,
    '🌧️ 即時降雨':'🌧️ Rain now'
,
    '👁️ 能見度':'👁️ Visibility'
,
    '💨 風場':'💨 Wind'
,
    '🌁 霧霾 AOD':'🌁 Haze AOD'
,
    '💧 相對濕度':'💧 Humidity'
,
    '🌡️ 氣溫':'🌡️ Temperature'
,
    '🌧️ 累積降水':'🌧️ Accumulated rain'
,
    '☀️ 短波':'☀️ Shortwave'
,
    '🛰️ 衛星雲遮罩':'🛰️ Satellite cloud mask'
,
    '🛰️ 雲頂高度':'🛰️ Cloud-top height'
,
    '🌃 夜間燈光':'🌃 Night lights'
,
    '低雲靠近山頭時常形成山霧，是拍山景與雲霧題材的主要參考。':'Low cloud near ridge tops often forms mountain fog; a key reference for mountain and cloud-fog subjects.'
,
    '薄高雲會把日出／日落染成霞光，作為霞光拍攝的參考。':'Thin high clouds tint sunrise/sunset into afterglow; a reference for afterglow shoots.'
,
    '地表短波輻射代表實際日照強度，用來判斷光線是否被雲擋住。':'Surface shortwave radiation shows the actual sunlight strength; use it to judge whether cloud blocks the light.'
,
    '收合':'Collapse'
,
    '詳細':'Details'
,
    '全部景點':'All spots'
,
    '先選景點':'Pick a spot first'
,
    '尚未建立題材 coverage':'No subject coverage built yet'
,
    '全部已建 coverage 題材':'All subjects with coverage'
,
    '粒子層 u/v 風場資料載入中…（sidecar 僅在開啟粒子動畫時下載，失敗時誠實退回無粒子層）':'Loading u/v wind data for the particle layer… (the sidecar is fetched only when the particle animation is on; on failure it honestly falls back to no particles)'
,
    '霧訊號較強':'Strong fog signal'
,
    '霾／氣膠訊號較強':'Strong haze/aerosol signal'
,
    '霧與霾訊號並存':'Both fog and haze signals'
,
    '低能見度，原因未定':'Low visibility, cause undetermined'
,
    '有氣膠訊號，但目前能見度未明顯下降':'Aerosol signal present, but visibility not clearly reduced'
,
    '目前無明顯霧／霾訊號':'No obvious fog/haze signal now'
,
    '能見度證據不足':'Insufficient visibility evidence'
,
    '中信心':'Medium confidence'
,
    '低信心':'Low confidence'
,
    '能見度 {v} km':'Visibility {v} km'
,
    '資料不足':'Insufficient data'
,
    '攝影環境診斷':'Photography environment diagnostic'
,
    '診斷用：GFS 能見度／低雲 + CWA RH + CAMS AOD／PM2.5；目前不影響攝影評分。':'Diagnostic only: GFS visibility/low cloud + CWA RH + CAMS AOD/PM2.5; it does not affect photography scoring.'
,
    '景點代表點':'Spot reference point'
,
    '有雲':'Cloudy'
,
    '晴空':'Clear'
,
    '此地區尚無可顯示的時間軸':'No displayable timeline for this region'
,
    '觀測時間 · {t} TST':'Observation time · {t} TST'
,
    '夜間燈光觀測日期 · {d}':'Night-lights observation date · {d}'
,
    'CAMS 預報時間 · {t} TST':'CAMS forecast time · {t} TST'
,
    '預報時間 · {t} · +{h}h{ref}':'Forecast time · {t} · +{h}h{ref}'
,
    '（參考）':' (reference)'
,
    '雲層透明度':'Cloud opacity'
,
    '圖層透明度':'Layer opacity'
,
    '雲層顯示強度':'Cloud display strength'
,
    '圖層顯示強度':'Layer display strength'
,
    '100% 顯示強度仍保留底圖；雲層最高不透明度限制為 78%':'100% strength still keeps the basemap visible; cloud opacity is capped at 78%'
,
    '調整圖層顯示強度':'Adjust layer display strength'
,
    '風向採 u/v 向量循環內插':'Wind direction uses cyclic u/v vector interpolation'
,
    '顯示雙線性內插':'Display uses bilinear interpolation'
,
    '原生約 {r} · 瀏覽格 {g}° · 觀測更新約 {m} 分鐘':'Native ≈ {r} · display grid {g}° · obs refresh ≈ {m} min'
,
    '原生約 {r} km · {la}°×{lo}° · 原生時間間隔 {h} h':'Native ≈ {r} km · {la}°×{lo}° · native time step {h} h'
,
    '原生約 {r} km · 瀏覽格 {g}° · 公開資料間隔 {h} h':'Native ≈ {r} km · display grid {g}° · public product interval {h} h'
,
    '原生約 ':'Native ≈ '
,
    'CAMS Global 原生約 {r} km · {h} h · 0.4° 取樣顯示格':'CAMS Global native ≈ {r} km · {h} h · 0.4° sampling display grid'
,
    '每日夜間燈光（原始 DNB）':'daily night lights (raw DNB)'
,
    '原生 ':'Native '
,
    '自動模式：依圖層選優先模型 · ':'Auto mode: picks the priority model per layer · '
,
    '資料年齡 {n} 分':'data age {n} min'
,
    '衛星觀測 ':'Satellite observation '
,
    '{n} 分前':'{n} min ago'
,
    '觀測 ':'Obs '
,
    '年度合成 ':'Annual composite '
,
    '資料更新 ':'Data updated '
,
    '模型起報 ':'Model cycle '
,
    '模型':'Model'
,
    '起報時間':'Init time'
,
    '解析度':'Resolution'
,
    '年度 ':'Annual '
,
    '更新 ':'Updated '
,
    '起報 ':'Cycle '
,
    '約 ':'≈ '
,
    '衛星觀測：JMA Himawari-9 / AHI · Distribution: NOAA NODD / AWS Open Data':'Satellite: JMA Himawari-9 / AHI · Distribution: NOAA NODD / AWS Open Data'
,
    '資料模型：JMA MSM · Open Data transport: <a href="https://registry.opendata.aws/open-meteo/" target="_blank" rel="noopener noreferrer">Open-Meteo AWS</a>':'Model data: JMA MSM · Open Data transport: <a href="https://registry.opendata.aws/open-meteo/" target="_blank" rel="noopener noreferrer">Open-Meteo AWS</a>'
,
    '霧霾資料：Copernicus CAMS Global · API: <a href="https://open-meteo.com/en/docs/air-quality-api" target="_blank" rel="noopener noreferrer">Open-Meteo</a>':'Haze data: Copernicus CAMS Global · API: <a href="https://open-meteo.com/en/docs/air-quality-api" target="_blank" rel="noopener noreferrer">Open-Meteo</a>'
,
    '夜間燈光：NASA GIBS VIIRS DNB（NOAA-20）· 每日原始夜間輻亮度；含雲污染、非無雲合成；不等同 Bortle 或天空亮度':'Night lights: NASA GIBS VIIRS DNB (NOAA-20) · daily raw nighttime radiance; cloud-affected, not a cloud-free composite; not equivalent to Bortle or sky brightness'
,
    '畫面資料範圍：—':'Displayed data range: —'
,
    '畫面資料範圍：{a} – {b}':'Displayed data range: {a} – {b}'
,
    'Himawari-9 AHI · 觀測':'Himawari-9 AHI · observation'
,
    'NASA GIBS VIIRS DNB（NOAA-20）· 每日夜間燈光':'NASA GIBS VIIRS DNB (NOAA-20) · daily night lights'
,
    '空白區＝目前 {p} 無資料，不代表晴朗；切換雲層時自動預報可能改用不同模型。':'Blank area = no data from the current {p}; not clear sky. Auto forecast may switch models when changing cloud layers.'
,
    '空白區＝目前 {p} 無資料，不代表晴朗。':'Blank area = no data from the current {p}; not clear sky.'
,
    '原始單位 m · 顯示 km':'Native unit m · displayed km'
,
    '單位 ':'Unit '
,
    '單張最新觀測':'single latest observation'
,
    '靜態環境背景，不隨氣象預報時間軸變化':'static environment background, not on the forecast timeline'
,
    '各模型保留自己的範圍／解析度／時間軸':'each model keeps its own coverage/resolution/timeline'
,
    '目前衛星觀測：0＝晴空、1＝有雲。這不是預報雲量百分比。':'Current satellite observation: 0 = clear, 1 = cloudy. This is not a forecast cloud percentage.'
,
    '使用 NOAA L2 雲頂高度與視差校正座標定位；缺值常代表晴空或沒有成功雲頂反演。':'Uses NOAA L2 cloud-top height with parallax-corrected coordinates; missing values usually mean clear sky or no successful cloud-top retrieval.'
,
    '雲頂高度不能證明下方沒有其他雲層，也不等同低／中／高雲量百分比。':'Cloud-top height cannot prove there are no other cloud layers below, and is not equivalent to low/mid/high cloud percentages.'
,
    'CWA M-A0064 目前未提供原生低／中／高雲量；不以相對濕度代理冒充雲量。':'CWA M-A0064 currently provides no native low/mid/high cloud fields; relative humidity proxies are not passed off as cloud cover.'
,
    '箭頭指示氣流吹往方向（疊加於風向色場之上）':'Arrows show where the airflow blows toward (overlaid on the wind-direction color field)'
,
    '衛星 presentation grid 最近鄰取樣（觀測／反演資料不做雙線性混合）':'Nearest-neighbor sampling on the satellite presentation grid (observation/retrieval data is never bilinearly blended)'
,
    '每日夜間燈光為 WMTS 顯示取樣；原始 DNB 含雲污染':'Daily night-lights display is WMTS display sampling; raw DNB is cloud-affected'
,
    '瀏覽器雙線性插值（風向以 u/v 向量循環插值；超出資料範圍不外推）':'Browser bilinear interpolation (wind direction via cyclic u/v vectors; no extrapolation beyond data coverage)'
,
    '每日原始 DNB：含雲污染，非無雲合成；無逐格品質旗標':'Daily raw DNB: cloud-affected, not a cloud-free composite; no per-cell quality flags'
,
    '觀測日期 {d}':'Observation date {d}'
,
    '取樣：':'Sampling: '
,
    '可從下拉選單或地圖上的景點點位選取。':'Select from the dropdown or a spot marker on the map.'
,
    '東 90°':'E 90°'
,
    '南 180°':'S 180°'
,
    '西 270°':'W 270°'
,
    '北 0°':'N 0°'
,
    '北 360°':'N 360°'
,
    '箭頭＝風去向':'arrow = wind blowing toward'
,
    '（游標查值）':' (cursor readout)'
,
    '展開／收合完整圖例刻度':'Expand/collapse the full legend ticks'
,
    '資料說明':'Data info'
,
    '觀測時間':'Observation time'
,
    '預報時間':'Forecast time'
,
    '前一個':'previous '
,
    '下一個':'next '
,
    '暫停':'Pause'
,
    '播放':'Play'
,
    '先選景點。題材涵蓋會同時標示 機位／主體／環境。':'Pick a spot first. Subject coverage lists camera / subject / environment together.'
,
    'Live WeatherGrid 已載入，subject-aware coverage bundle 背景載入中…':'Live WeatherGrid loaded; subject-aware coverage bundle loading in background…'
,
    '⚠ Live WeatherGrid 已載入，但尚未發布 subject-aware coverage bundle。請執行 publish_preview。':'⚠ Live WeatherGrid loaded, but the subject-aware coverage bundle is not published yet. Run publish_preview.'
,
    '⚠ 此景點尚未進入 B120/B121 coverage migration；目前不能宣稱所有題材的相機與被攝主體均已涵蓋。':'⚠ This spot has not entered the B120/B121 coverage migration; camera and subject coverage for all subjects cannot be claimed yet.'
,
    '題材涵蓋 {a} / {b} 個；其中 {c} 個仍在補齊。':'Subject coverage {a} / {b}; {c} still being completed.'
,
    '遷移完成 {a} / {b} 個題材':'Migration complete {a} / {b} subjects'
,
    '圖例色階上限 {a}':'legend scale tops out at {a}'
,
    '風向箭頭已顯示（風速色階此時段無可繪資料）':'Wind-direction arrows are shown (no drawable wind-speed color field this hour)'
,
    'Himawari-9 觀測載入中，目前畫面暫以 {p} 呈現。':'Himawari-9 observation is still loading; the map is temporarily rendered from {p}.'
,
    '機位 {a} · 主體 {b} · 環境 {c}':'Camera {a} · Subject {b} · Environment {c}'
,
    '✓ 目前 WeatherGrid bbox 可涵蓋已建立的題材視野。':'✓ The current WeatherGrid bbox covers the built subject viewports.'
,
    '⚠ 目前 WeatherGrid bbox 無法完整涵蓋已建立題材視野。':'⚠ The current WeatherGrid bbox cannot fully cover the built subject viewports.'
,
    '選擇單一題材可檢查 機位／主體／環境。':'Pick a single subject to inspect camera / subject / environment.'
,
    '✓ 當前氣象資料涵蓋題材 viewport。':'✓ Current weather data covers the subject viewport.'
,
    '⚠ 題材 viewport 超出當前氣象資料範圍；空白區不可視為晴朗。':'⚠ The subject viewport exceeds current weather data coverage; blank areas are not clear sky.'
,
    '能見度大量達模型上限，實際遠距能見度可能高於圖示值。':'Visibility frequently hits the model ceiling; actual long-range visibility may exceed the displayed value.'
,
    '此圖層在目前時段幾乎沒有空間差異；可能是合理狀態，仍建議搭配相鄰時段判讀。':'This layer shows almost no spatial variation in the current frame; that may be legitimate — still read it alongside adjacent times.'
,
    '此圖層有資料品質提示，請搭配相鄰時段與其他模型判讀。':'This layer has a data-quality note; read it alongside adjacent times and other models.'
,
    '資料品質':'Data quality'
,
    '⚠️ 目前顯示 DEMO fixture；發布 live WeatherGrid 後會自動採 ICON cloud / GFS fallback。':'⚠️ Showing the DEMO fixture; once live WeatherGrid is published it auto-switches to ICON cloud / GFS fallback.'
,
    'QC 未提供':'QC not provided'
,
    '△ QC 資料未提供':'△ QC data not provided'
,
    '資料層未顯示':'Data layer not drawn'
,
    '底圖逾時，資料層未顯示':'Basemap timed out; data layer not drawn'
,
    '資料層未顯示（此圖層無可繪資料）':'Data layer not drawn (no drawable data for this layer)'
,
    '觀測正常':'Observation OK'
,
    '最近鄰對位 p99 {a} km · 最大 {b} km':'Nearest-neighbor alignment p99 {a} km · max {b} km'
,
    '無對位距離 QC':'No alignment-distance QC'
,
    '有效 {a} / {b} 格':'{a} / {b} cells valid'
,
    '最新觀測 · {a}':'latest observation · {a}'
,
    '分鐘前':'min ago'
,
    '時間未知':'Time unknown'
,
    '雲頂高度缺值可為晴空／無反演，不視為資料錯誤。':'Missing cloud-top height can mean clear sky or a failed retrieval; it is not treated as a data error.'
,
    '資料正常':'Data OK'
,
    '需注意':'Caution'
,
    '內部 QC 代碼':'internal QC code'
,
    '載入失敗':'Load failed'
,
    '尚未選取':'Not selected'
,
    '☁️ 低雲':'☁️ Low cloud'
,
    '🌁 PM2.5':'🌁 PM2.5'
,
    '925 hPa 風向':'925 hPa wind direction'
,
    '850 hPa 風向':'850 hPa wind direction'
,
    '700 hPa 風向':'700 hPa wind direction'
,
    'AOD 550 nm':'AOD 550 nm'
,
    'PM2.5':'PM2.5'
,
    '未建立方位資料，僅顯示機位（不以全向環冒充主體扇）。':'No bearing geometry yet — only camera positions are shown (an omni ring is not passed off as a subject sector).'
,
    '全站導覽':'Site navigation'
    },
    'ja':{
    '底圖載入中…':'背景地図を読み込み中…'
,
    '此環境不支援 WebGL，地圖無法顯示；請改用支援 WebGL 的瀏覽器。':'この環境では WebGL が使えないため、地図を表示できません。WebGL 対応のブラウザをご利用ください。'
,
    '底圖逾時 · Canvas fallback':'背景地図がタイムアウト · Canvas フォールバック'
,
    '圖資載入失敗 · Canvas fallback':'図版の読み込みに失敗 · Canvas フォールバック'
,
    '底圖離線 · Canvas fallback':'背景地図がオフライン · Canvas フォールバック'
,
    '此地區尚無已發布資料源':'この地域にはまだ公開済みのデータソースがありません'
,
    '資料載入中…':'データを読み込み中…'
,
    'DEMO 範例資料':'DEMO サンプルデータ'
,
    '已載入':'読み込み済み'
,
    'CAMS Global · 霧霾':'CAMS Global · ヘイズ'
,
    'NASA GIBS · 每日夜間燈光':'NASA GIBS · 日次夜間ライト'
,
    '自動':'自動'
,
    '全雲量':'全雲量'
,
    '低雲':'下層雲'
,
    '中雲':'中層雲'
,
    '高雲':'上層雲'
,
    '衛星雲遮罩':'衛星雲マスク'
,
    '雲頂高度':'雲頂高度'
,
    '能見度':'視程'
,
    '降雨率':'降雨強度'
,
    '10 m 風場':'10 m 風'
,
    '10 m 風向':'10 m 風向'
,
    '925 hPa 風場（約 1.2 km 高）':'925 hPa 風（約 1.2 km 高度）'
,
    '925 hPa 風向（約 1.2 km 高）':'925 hPa 風向（約 1.2 km 高度）'
,
    '850 hPa 風場（約 1.5 km 高）':'850 hPa 風（約 1.5 km 高度）'
,
    '850 hPa 風向（約 1.5 km 高）':'850 hPa 風向（約 1.5 km 高度）'
,
    '700 hPa 風場（約 3 km 高）':'700 hPa 風（約 3 km 高度）'
,
    '700 hPa 風向（約 3 km 高）':'700 hPa 風向（約 3 km 高度）'
,
    '925 hPa 氣溫（約 1.2 km 高）':'925 hPa 気温（約 1.2 km 高度）'
,
    '850 hPa 氣溫（約 1.5 km 高）':'850 hPa 気温（約 1.5 km 高度）'
,
    '700 hPa 氣溫（約 3 km 高）':'700 hPa 気温（約 3 km 高度）'
,
    '2 m 氣溫':'2 m 気温'
,
    '2 m 相對濕度':'2 m 相対湿度'
,
    '累積降水':'積算降水'
,
    '地表淨短波輻射':'地表純短波放射'
,
    '夜間燈光':'夜間ライト'
,
    '☁️ 全雲量':'☁️ 全雲量'
,
    '🌫️ 山霧':'🌫️ 山霧'
,
    '☁️ 中雲':'☁️ 中層雲'
,
    '🌤️ 高雲':'🌤️ 上層雲'
,
    '🌧️ 即時降雨':'🌧️ 降雨率'
,
    '👁️ 能見度':'👁️ 視程'
,
    '💨 風場':'💨 風'
,
    '🌁 霧霾 AOD':'🌁 ヘイズ AOD'
,
    '💧 相對濕度':'💧 相対湿度'
,
    '🌡️ 氣溫':'🌡️ 気温'
,
    '🌧️ 累積降水':'🌧️ 積算降水'
,
    '☀️ 短波':'☀️ 短波'
,
    '🛰️ 衛星雲遮罩':'🛰️ 衛星雲マスク'
,
    '🛰️ 雲頂高度':'🛰️ 雲頂高度'
,
    '🌃 夜間燈光':'🌃 夜間ライト'
,
    '低雲靠近山頭時常形成山霧，是拍山景與雲霧題材的主要參考。':'尾根付近の下層雲は山霧を作ることが多く、山景や雲霧の題材の主要な参考です。'
,
    '薄高雲會把日出／日落染成霞光，作為霞光拍攝的參考。':'薄い上層雲は日の出・日の入りを霞光に染めます。霞光撮影の参考に。'
,
    '地表短波輻射代表實際日照強度，用來判斷光線是否被雲擋住。':'地表短波放射は実際の日照強度を示し、光が雲に遮られているかの判断に使います。'
,
    '收合':'折りたたむ'
,
    '詳細':'詳細'
,
    '全部景點':'全スポット'
,
    '先選景點':'先にスポットを選択'
,
    '尚未建立題材 coverage':'題材 coverage は未作成'
,
    '全部已建 coverage 題材':'作成済み coverage の全題材'
,
    '粒子層 u/v 風場資料載入中…（sidecar 僅在開啟粒子動畫時下載，失敗時誠實退回無粒子層）':'粒子レイヤーの u/v 風データを読み込み中…（sidecar は粒子アニメ有効時のみ取得し、失敗時は正直に粒子なしへ戻ります）'
,
    '霧訊號較強':'霧シグナルが強い'
,
    '霾／氣膠訊號較強':'もや／エアロゾルシグナルが強い'
,
    '霧與霾訊號並存':'霧ともやのシグナルが併存'
,
    '低能見度，原因未定':'視程低下、原因未確定'
,
    '有氣膠訊號，但目前能見度未明顯下降':'エアロゾルシグナルあり。ただし現在の視程は明確には低下していません'
,
    '目前無明顯霧／霾訊號':'現在は目立った霧／もやのシグナルなし'
,
    '能見度證據不足':'視程の証拠が不足'
,
    '中信心':'中程度の確度'
,
    '低信心':'低い確度'
,
    '能見度 {v} km':'視程 {v} km'
,
    '資料不足':'データ不足'
,
    '攝影環境診斷':'撮影環境診断'
,
    '診斷用：GFS 能見度／低雲 + CWA RH + CAMS AOD／PM2.5；目前不影響攝影評分。':'診断用：GFS 視程／下層雲 + CWA RH + CAMS AOD／PM2.5。現在は撮影スコアに影響しません。'
,
    '景點代表點':'スポット代表点'
,
    '有雲':'雲あり'
,
    '晴空':'快晴'
,
    '此地區尚無可顯示的時間軸':'この地域には表示できるタイムラインがありません'
,
    '觀測時間 · {t} TST':'観測時刻 · {t} TST'
,
    '夜間燈光觀測日期 · {d}':'夜間ライト観測日 · {d}'
,
    'CAMS 預報時間 · {t} TST':'CAMS 予報時刻 · {t} TST'
,
    '預報時間 · {t} · +{h}h{ref}':'予報時刻 · {t} · +{h}h{ref}'
,
    '（參考）':'（参考）'
,
    '雲層透明度':'雲の不透明度'
,
    '圖層透明度':'レイヤーの不透明度'
,
    '雲層顯示強度':'雲の表示強度'
,
    '圖層顯示強度':'レイヤー表示強度'
,
    '100% 顯示強度仍保留底圖；雲層最高不透明度限制為 78%':'100% でも背景地図は残ります。雲の不透明度上限は 78% です'
,
    '調整圖層顯示強度':'レイヤー表示強度を調整'
,
    '風向採 u/v 向量循環內插':'風向は u/v ベクトルの循環補間を使用'
,
    '顯示雙線性內插':'表示は双線形補間'
,
    '原生約 {r} · 瀏覽格 {g}° · 觀測更新約 {m} 分鐘':'ネイティブ約 {r} · 表示グリッド {g}° · 観測更新約 {m} 分'
,
    '原生約 {r} km · {la}°×{lo}° · 原生時間間隔 {h} h':'ネイティブ約 {r} km · {la}°×{lo}° · ネイティブ時間間隔 {h} h'
,
    '原生約 {r} km · 瀏覽格 {g}° · 公開資料間隔 {h} h':'ネイティブ約 {r} km · 表示グリッド {g}° · 公開データ間隔 {h} h'
,
    '原生約 ':'ネイティブ約 '
,
    'CAMS Global 原生約 {r} km · {h} h · 0.4° 取樣顯示格':'CAMS Global ネイティブ約 {r} km · {h} h · 0.4° サンプリング表示グリッド'
,
    '每日夜間燈光（原始 DNB）':'日次夜間ライト（生 DNB）'
,
    '原生 ':'ネイティブ '
,
    '自動模式：依圖層選優先模型 · ':'自動モード：レイヤーごとに優先モデルを選択 · '
,
    '資料年齡 {n} 分':'データ年齢 {n} 分'
,
    '衛星觀測 ':'衛星観測 '
,
    '{n} 分前':'{n} 分前'
,
    '觀測 ':'観測 '
,
    '年度合成 ':'年次合成 '
,
    '資料更新 ':'データ更新 '
,
    '模型起報 ':'モデル起報 '
,
    '模型':'モデル'
,
    '起報時間':'起報時刻'
,
    '解析度':'解像度'
,
    '年度 ':'年次 '
,
    '更新 ':'更新 '
,
    '起報 ':'起報 '
,
    '約 ':'約 '
,
    '衛星觀測：JMA Himawari-9 / AHI · Distribution: NOAA NODD / AWS Open Data':'衛星観測：JMA Himawari-9 / AHI · 配信: NOAA NODD / AWS Open Data'
,
    '資料模型：JMA MSM · Open Data transport: <a href="https://registry.opendata.aws/open-meteo/" target="_blank" rel="noopener noreferrer">Open-Meteo AWS</a>':'モデルデータ：JMA MSM · Open Data transport: <a href="https://registry.opendata.aws/open-meteo/" target="_blank" rel="noopener noreferrer">Open-Meteo AWS</a>'
,
    '霧霾資料：Copernicus CAMS Global · API: <a href="https://open-meteo.com/en/docs/air-quality-api" target="_blank" rel="noopener noreferrer">Open-Meteo</a>':'ヘイズデータ：Copernicus CAMS Global · API: <a href="https://open-meteo.com/en/docs/air-quality-api" target="_blank" rel="noopener noreferrer">Open-Meteo</a>'
,
    '夜間燈光：NASA GIBS VIIRS DNB（NOAA-20）· 每日原始夜間輻亮度；含雲污染、非無雲合成；不等同 Bortle 或天空亮度':'夜間ライト：NASA GIBS VIIRS DNB（NOAA-20）· 衛星の夜間放射輝度（毎日）。雲の影響を含み、雲なし合成ではありません。Bortle や天空亮度と同一ではありません'
,
    '畫面資料範圍：—':'表示データ範囲: —'
,
    '畫面資料範圍：{a} – {b}':'表示データ範囲: {a} – {b}'
,
    'Himawari-9 AHI · 觀測':'Himawari-9 AHI · 観測'
,
    'NASA GIBS VIIRS DNB（NOAA-20）· 每日夜間燈光':'NASA GIBS VIIRS DNB（NOAA-20）· 日次夜間ライト'
,
    '空白區＝目前 {p} 無資料，不代表晴朗；切換雲層時自動預報可能改用不同模型。':'空白部＝現在の {p} にはデータがなく、晴れを意味しません。雲レイヤー切替時に自動予報は別のモデルを使う場合があります。'
,
    '空白區＝目前 {p} 無資料，不代表晴朗。':'空白部＝現在の {p} にはデータがなく、晴れを意味しません。'
,
    '原始單位 m · 顯示 km':'原生単位 m · 表示 km'
,
    '單位 ':'単位 '
,
    '單張最新觀測':'単一の最新観測'
,
    '靜態環境背景，不隨氣象預報時間軸變化':'静的な環境背景。気象予報タイムラインには追従しません'
,
    '各模型保留自己的範圍／解析度／時間軸':'各モデルは独自の範囲／解像度／タイムラインを保持します'
,
    '目前衛星觀測：0＝晴空、1＝有雲。這不是預報雲量百分比。':'現在の衛星観測：0＝快晴、1＝雲あり。予報雲量のパーセントではありません。'
,
    '使用 NOAA L2 雲頂高度與視差校正座標定位；缺值常代表晴空或沒有成功雲頂反演。':'NOAA L2 雲頂高度と視差補正座標で位置付けます。欠損は多くの場合、快晴か雲頂反演の失敗を意味します。'
,
    '雲頂高度不能證明下方沒有其他雲層，也不等同低／中／高雲量百分比。':'雲頂高度は下に他の雲層がないことを証明できず、下層／中層／上層雲量のパーセントとも同一ではありません。'
,
    'CWA M-A0064 目前未提供原生低／中／高雲量；不以相對濕度代理冒充雲量。':'CWA M-A0064 は現在ネイティブの下層／中層／上層雲量を提供しません。相対湿度の代理を雲量と見せかけません。'
,
    '箭頭指示氣流吹往方向（疊加於風向色場之上）':'矢印は気流が吹いていく向きを示します（風向カラーフィールドの上に重ねます）'
,
    '衛星 presentation grid 最近鄰取樣（觀測／反演資料不做雙線性混合）':'衛星表示グリッドの最近隣サンプリング（観測／反演データは双線形混合しません）'
,
    '每日夜間燈光為 WMTS 顯示取樣；原始 DNB 含雲污染':'日次夜間ライトは WMTS 表示サンプリングです。生 DNB には雲の影響が含まれます'
,
    '瀏覽器雙線性插值（風向以 u/v 向量循環插值；超出資料範圍不外推）':'ブラウザー双線形補間（風向は u/v ベクトル循環補間。データ範囲外は外挿しません）'
,
    '每日原始 DNB：含雲污染，非無雲合成；無逐格品質旗標':'毎日の生 DNB：雲の影響を含み、雲なし合成ではありません。セルごとの品質フラグはありません'
,
    '觀測日期 {d}':'観測日 {d}'
,
    '取樣：':'サンプリング: '
,
    '可從下拉選單或地圖上的景點點位選取。':'ドロップダウンまたは地図上のスポットから選択できます。'
,
    '東 90°':'東 90°'
,
    '南 180°':'南 180°'
,
    '西 270°':'西 270°'
,
    '北 0°':'北 0°'
,
    '北 360°':'北 360°'
,
    '箭頭＝風去向':'矢印＝風の向かう先'
,
    '（游標查值）':'（カーソル照合）'
,
    '展開／收合完整圖例刻度':'凡例の全目盛りを展開／折りたたむ'
,
    '資料說明':'データ解説'
,
    '觀測時間':'観測時刻'
,
    '預報時間':'予報時刻'
,
    '前一個':'前の'
,
    '下一個':'次の'
,
    '暫停':'一時停止'
,
    '播放':'再生'
,
    '先選景點。題材涵蓋會同時標示 機位／主體／環境。':'先にスポットを選択。題材カバーは 機位／主題／環境 を同時に示します。'
,
    'Live WeatherGrid 已載入，subject-aware coverage bundle 背景載入中…':'Live WeatherGrid を読み込み済み。subject-aware coverage bundle をバックグラウンドで読み込み中…'
,
    '⚠ Live WeatherGrid 已載入，但尚未發布 subject-aware coverage bundle。請執行 publish_preview。':'⚠ Live WeatherGrid を読み込み済みですが、subject-aware coverage bundle が未公開です。publish_preview を実行してください。'
,
    '⚠ 此景點尚未進入 B120/B121 coverage migration；目前不能宣稱所有題材的相機與被攝主體均已涵蓋。':'⚠ このスポットはまだ B120/B121 coverage migration に入っていません。全題材のカメラと被写体のカバーは現時点で主張できません。'
,
    '題材涵蓋 {a} / {b} 個；其中 {c} 個仍在補齊。':'題材カバー {a} / {b} 件。うち {c} 件を補完中です。'
,
    '遷移完成 {a} / {b} 個題材':'移行完了 {a} / {b} 題材'
,
    '圖例色階上限 {a}':'凡例スケール上限 {a}'
,
    '風向箭頭已顯示（風速色階此時段無可繪資料）':'風向矢印は表示中（この時刻の風速カラーフィールドは描画データなし）'
,
    'Himawari-9 觀測載入中，目前畫面暫以 {p} 呈現。':'「Himawari-9」観測を読み込み中。現在の画面は一時的に {p} で描画されています。'
,
    '機位 {a} · 主體 {b} · 環境 {c}':'機位 {a} · 主題 {b} · 環境 {c}'
,
    '✓ 目前 WeatherGrid bbox 可涵蓋已建立的題材視野。':'✓ 現在の WeatherGrid bbox は作成済みの題材ビューポートをカバーします。'
,
    '⚠ 目前 WeatherGrid bbox 無法完整涵蓋已建立題材視野。':'⚠ 現在の WeatherGrid bbox は作成済みの題材ビューポートを完全にはカバーできません。'
,
    '選擇單一題材可檢查 機位／主體／環境。':'単一の題材を選ぶと 機位／主題／環境 を確認できます。'
,
    '✓ 當前氣象資料涵蓋題材 viewport。':'✓ 現在の気象データは題材 viewport をカバーします。'
,
    '⚠ 題材 viewport 超出當前氣象資料範圍；空白區不可視為晴朗。':'⚠ 題材 viewport が現在の気象データ範囲を超えています。空白部は晴れと見なせません。'
,
    '能見度大量達模型上限，實際遠距能見度可能高於圖示值。':'視程がモデル上限に多く達しており、実際の遠距離視程は表示値より良い場合があります。'
,
    '此圖層在目前時段幾乎沒有空間差異；可能是合理狀態，仍建議搭配相鄰時段判讀。':'このレイヤーは現在のフレームで空間差がほとんどありません。妥当な状態の可能性がありますが、隣接時刻と併せて判断してください。'
,
    '此圖層有資料品質提示，請搭配相鄰時段與其他模型判讀。':'このレイヤーにはデータ品質の注意があります。隣接時刻と他モデルと併せて判断してください。'
,
    '資料品質':'データ品質'
,
    '⚠️ 目前顯示 DEMO fixture；發布 live WeatherGrid 後會自動採 ICON cloud / GFS fallback。':'⚠️ 現在は DEMO fixture を表示。Live WeatherGrid の公開後は自動で ICON cloud / GFS フォールバックに切り替わります。'
,
    'QC 未提供':'QC 未提供'
,
    '△ QC 資料未提供':'△ QC データ未提供'
,
    '資料層未顯示':'データレイヤー未表示'
,
    '底圖逾時，資料層未顯示':'背景地図がタイムアウトし、データレイヤーは未表示'
,
    '資料層未顯示（此圖層無可繪資料）':'データレイヤー未表示（このレイヤーに描画可能なデータなし）'
,
    '觀測正常':'観測正常'
,
    '最近鄰對位 p99 {a} km · 最大 {b} km':'最近隣対位 p99 {a} km · 最大 {b} km'
,
    '無對位距離 QC':'対位距離 QC なし'
,
    '有效 {a} / {b} 格':'有効 {a} / {b} セル'
,
    '最新觀測 · {a}':'最新観測 · {a}'
,
    '分鐘前':'分前'
,
    '時間未知':'時刻不明'
,
    '雲頂高度缺值可為晴空／無反演，不視為資料錯誤。':'雲頂高度の欠損は快晴／反演失敗の可能性があり、データエラーとは扱いません。'
,
    '資料正常':'データ正常'
,
    '需注意':'要注意'
,
    '內部 QC 代碼':'内部 QC コード'
,
    '載入失敗':'読み込み失敗'
,
    '尚未選取':'未選択'
,
    '☁️ 低雲':'☁️ 下層雲'
,
    '🌁 PM2.5':'🌁 PM2.5'
,
    '925 hPa 風向':'925 hPa 風向'
,
    '850 hPa 風向':'850 hPa 風向'
,
    '700 hPa 風向':'700 hPa 風向'
,
    'AOD 550 nm':'AOD 550 nm'
,
    'PM2.5':'PM2.5'
,
    '未建立方位資料，僅顯示機位（不以全向環冒充主體扇）。':'方位データが未登録のため、撮影ポジションのみ表示します（全周リングを被写体セクターの代用にはしません）。'
,
    '全站導覽':'サイト内ナビゲーション'
    }
  };

  function applyStaticI18n(){
    const dict=WM_STATIC[WM_LANG]||WM_STATIC['zh-TW'];
    document.querySelectorAll('[data-i18n]').forEach(el=>{
      const v=dict[el.dataset.i18n];
      if(typeof v==='string'&&v) el.textContent=v;
    });
    // CL-I18N-12B: aria-label / title / placeholder are their own attributes —
    // an element that carries ONLY data-i18n-aria (e.g. #reset-view, whose
    // visible text lives in a child span) never matched the [data-i18n] loop
    // above, so every such aria-label stayed zh-TW in en/ja.
    document.querySelectorAll('[data-i18n-aria]').forEach(el=>{
      const k=el.getAttribute('data-i18n-aria');
      if(k&&dict[k]) el.setAttribute('aria-label',dict[k]);
    });
    document.querySelectorAll('[data-i18n-title]').forEach(el=>{
      const k=el.getAttribute('data-i18n-title');
      if(k&&dict[k]) el.setAttribute('title',dict[k]);
    });
    // CL-UI-102: placeholder i18n for the bottom-sheet search input.
    document.querySelectorAll('[data-i18n-ph]').forEach(el=>{
      const k=el.getAttribute('data-i18n-ph');
      if(k&&dict[k]) el.setAttribute('placeholder',dict[k]);
    });
  }
  applyStaticI18n();
  // CL-I18N-12B: the shared site-nav markup must stay byte-identical across all
  // six pages (CL-UI-28 pins that), so its aria-label is localized here at
  // runtime instead of with a data-i18n-aria attribute in weather-map.html.
  (() => {
    const nav=document.querySelector('.site-nav');
    if(nav && WM_LANG!=='zh-TW') nav.setAttribute('aria-label', wmT('全站導覽'));
  })();


  // CL-WG-04 region-scoped source manifest. Every region only lists sources
  // whose published bundle fully covers the region bbox (see
  // assets/weather-map-regions.js for the bbox constants and coverage rule).
  // Source order is photographer-first priority: highest usable resolution /
  // most complete photography fields first, free sources only.
  const REGION_SOURCE_CATALOG = {
    gfs: {
      label: 'GFS 0.25°',
      field: 'data',
      layers: ['total_cloud_percent','low_cloud_percent','mid_cloud_percent','high_cloud_percent','visibility_km','precip_rate_mm_h','wind_speed_10m_m_s','wind_direction_10m_deg'],
      coverage: {
        // CL-WG-13: matches the gfs_tw_weather_browser.json fetch window
        // (gfs_raw_poc.py TAIWAN_BBOX) — the full CWA official cloud-map
        // extent; GFS is the single full-frame main source for tw (方案 A).
        tw: {leftlon:105, rightlon:145, bottomlat:5, toplat:40},
        jp: {leftlon:122, rightlon:146, bottomlat:24, toplat:46},
        us: {leftlon:-125, rightlon:-70.5, bottomlat:25, toplat:49.5},
        ak: {leftlon:-158, rightlon:-132, bottomlat:55, toplat:69.5},
        hi: {leftlon:-160.3, rightlon:-154.8, bottomlat:18.8, toplat:22.4}
      },
      file: region => region === 'tw' ? 'gfs_tw_weather_browser.json' : `gfs_${region}_weather_browser.json`,
      qcFile: region => region === 'tw' ? 'gfs_tw_weather_qc.json' : `gfs_${region}_weather_qc.json`
    },
    icon: {
      label: 'ICON Global',
      field: 'iconData',
      layers: ['low_cloud_percent','mid_cloud_percent','high_cloud_percent'],
      coverage: {
        // CL-WG-13: ICON follows the tw display range too (global free source;
        // icon_global_cloud_poc.py reuses gfs_raw_poc.py TAIWAN_BBOX).
        tw: {leftlon:105, rightlon:145, bottomlat:5, toplat:40},
        jp: {leftlon:122, rightlon:146, bottomlat:24, toplat:46},
        us: {leftlon:-125, rightlon:-70.5, bottomlat:25, toplat:49.5},
        ak: {leftlon:-158, rightlon:-132, bottomlat:55, toplat:69.5},
        hi: {leftlon:-160.3, rightlon:-154.8, bottomlat:18.8, toplat:22.4}
      },
      file: region => region === 'tw' ? 'icon_tw_cloud_browser.json' : `icon_${region}_cloud_browser.json`,
      qcFile: region => region === 'tw' ? 'icon_tw_cloud_qc.json' : `icon_${region}_cloud_qc.json`
    },
    cwa: {
      label: 'CWA WRF 3 km',
      field: 'cwaData',
      layers: ['relative_humidity_2m_percent','temperature_2m_c','precip_total_mm','shortwave_flux_w_m2','wind_speed_10m_m_s','wind_direction_10m_deg','temperature_925hpa_c','temperature_850hpa_c','temperature_700hpa_c','wind_speed_925hpa_m_s','wind_direction_925hpa_deg','wind_speed_850hpa_m_s','wind_direction_850hpa_deg','wind_speed_700hpa_m_s','wind_direction_700hpa_deg'],
      coverage: {
        tw: {leftlon:117.5, rightlon:125.5, bottomlat:20, toplat:27}
      },
      file: region => region === 'tw' ? 'cwa_wrf3_tw_weather_browser.json' : `cwa_wrf3_${region}_weather_browser.json`,
      qcFile: region => region === 'tw' ? 'cwa_wrf3_tw_weather_qc.json' : `cwa_wrf3_${region}_weather_qc.json`
    },
    jma: {
      label: 'JMA MSM 5 km',
      field: 'jmaData',
      layers: ['total_cloud_percent','low_cloud_percent','mid_cloud_percent','high_cloud_percent'],
      coverage: {
        // MSM native domain starts at 120.0625°E / 22.45°N in the HTTP
        // transport, so the bundle does NOT cover the TW region bbox and is
        // withheld from the Taiwan dropdown (owner rule); it fully covers Japan.
        tw: {leftlon:120.0625, rightlon:124.5, bottomlat:22.45, toplat:27},
        jp: {leftlon:122, rightlon:146, bottomlat:24, toplat:46}
      },
      file: region => region === 'tw' ? 'jma_msm_tw_cloud_browser.json' : `jma_msm_${region}_cloud_browser.json`,
      qcFile: region => region === 'tw' ? 'jma_msm_tw_cloud_qc.json' : `jma_msm_${region}_cloud_qc.json`
    },
    himawari: {
      label: 'Himawari-9 2 km',
      field: 'himawariData',
      layers: ['observed_cloud_mask','cloud_top_height_m'],
      coverage: {
        // CL-WG-17: bundle widened to the full tw display frame (CL-WG-13
        // extent, 105–145/5–40); himawari9_weathergrid_browser_bundle.py
        // OUTPUT_BBOX is the same box at a 0.04° presentation grid.
        tw: {leftlon:105, rightlon:145, bottomlat:5, toplat:40}
      },
      file: region => region === 'tw' ? 'himawari9_tw_cloud_browser.json' : `himawari9_${region}_cloud_browser.json`,
      qcFile: region => region === 'tw' ? 'himawari9_tw_cloud_qc.json' : `himawari9_${region}_cloud_qc.json`
    },
    cams: {
      label: 'CAMS Global · 霧霾',
      field: 'camsData',
      layers: ['aerosol_optical_depth_550nm','pm2_5_ug_m3'],
      coverage: {
        // CL-WG-13: CAMS follows the tw display range too (global free source;
        // cams_aod_weathergrid.py TAIWAN_BBOX, 0.4° request lattice margin).
        tw: {leftlon:104.8, rightlon:145.2, bottomlat:4.8, toplat:40},
        jp: {leftlon:122, rightlon:146, bottomlat:24, toplat:46},
        us: {leftlon:-125, rightlon:-70.5, bottomlat:25, toplat:49.5},
        ak: {leftlon:-158, rightlon:-132, bottomlat:55, toplat:69.5},
        hi: {leftlon:-160.3, rightlon:-154.8, bottomlat:18.8, toplat:22.4}
      },
      file: region => region === 'tw' ? 'cams_global_tw_aod_browser.json' : `cams_global_${region}_aod_browser.json`,
      qcFile: region => region === 'tw' ? 'cams_global_tw_aod_qc.json' : `cams_global_${region}_aod_qc.json`
    },
    viirs: {
      label: 'NASA GIBS · 每日夜間燈光',
      field: 'viirsData',
      layers: ['nighttime_lights_radiance_nw_cm2_sr'],
      coverage: {
        tw: {leftlon:117.5, rightlon:123.5, bottomlat:20.5, toplat:26.75},
        jp: {leftlon:122, rightlon:146, bottomlat:24, toplat:46},
        us: {leftlon:-125, rightlon:-70.5, bottomlat:25, toplat:49.5}
      },
      file: region => region === 'tw' ? 'viirs_nightlights_tw_browser.json' : `viirs_nightlights_${region}_browser.json`,
      qcFile: region => region === 'tw' ? 'viirs_nightlights_tw_qc.json' : `viirs_nightlights_${region}_qc.json`
    }
  };

  // Photographer-first priority order used for the region source dropdown.
  const REGION_SOURCE_PRIORITY = ['gfs','icon','cwa','jma','himawari','cams','viirs'];
  const REGION_BASELINE_SOURCE = 'gfs';

  function regionManifest(regionId){
    const enabled = window.WeatherMapRegions.sourcesForRegion(regionId, REGION_SOURCE_CATALOG);
    return REGION_SOURCE_PRIORITY
      .filter(id => enabled.includes(id))
      .map(id => ({id, ...REGION_SOURCE_CATALOG[id]}));
  }

  function regionBbox(){
    return window.WeatherMapRegions.REGION_BBOXES[state.region];
  }

  // CL-WG-27: container aspect-ratio hugs the region bbox's Web Mercator
  // visual proportion (CL-WG-25: fixed 1.46:1 letterboxed tw, ~22 deg of
  // surplus ocean horizontally). Pure per-region value from
  // WeatherMapRegions.regionMercatorAspect; set as a CSS variable on the
  // .map-wrap container so desktop and mobile both follow the active region
  // (tw 1.033 / jp 0.883 / us 1.741 / ak 0.816 / hi 1.431). Called from
  // activateRegion, so every entry path (initial load, region switch) lands.
  function applyRegionAspect(regionId){
    const aspect = window.WeatherMapRegions.regionMercatorAspect(regionId);
    if(!Number.isFinite(aspect) || aspect <= 0) return;
    document.querySelectorAll('.map-wrap').forEach(el => {
      el.style.setProperty('--wg-map-aspect', String(aspect));
    });
  }

  // CL-WG-16: color/opacity rendering lives in assets/weather-map-palette.js —
  // the single source shared with the CI-side PNG prerender generator, so the
  // pre-rendered frames use exactly the same配色函式 as live rendering.
  const {
    CLOUD_PERCENT_BREAKS, CLOUD_PERCENT_BANDS, LOW_CLOUD_PERCENT_BANDS, CLOUD_OPACITY_STOPS,
    CLOUD_MAX_OVERLAY_ALPHA, normalizedValue, interpolateStops,
    cloudColorFor, layerOpacityCap, cellOpacityFor, colorFor
  } = window.WeatherMapPalette;
  const PNG_PALETTE_VERSION = window.WeatherMapPalette.PALETTE_VERSION;


  // Labels only — palette/domain/scale/ticks come from the shared
  // WeatherMapPalette.LAYER_RENDER_CONFIG (CL-WG-16 single render source).
  const layerConfig = {};
  layerConfig['total_cloud_percent']={label:'全雲量',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['total_cloud_percent']};
  layerConfig['low_cloud_percent']={label:'低雲',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['low_cloud_percent']};
  layerConfig['mid_cloud_percent']={label:'中雲',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['mid_cloud_percent']};
  layerConfig['high_cloud_percent']={label:'高雲',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['high_cloud_percent']};
  layerConfig['observed_cloud_mask']={label:'衛星雲遮罩',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['observed_cloud_mask']};
  layerConfig['cloud_top_height_m']={label:'雲頂高度',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['cloud_top_height_m']};
  layerConfig['visibility_km']={label:'能見度',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['visibility_km']};
  layerConfig['precip_rate_mm_h']={label:'降雨率',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['precip_rate_mm_h']};
  layerConfig['wind_speed_10m_m_s']={label:'10 m 風場',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['wind_speed_10m_m_s']};
  layerConfig['wind_direction_10m_deg']={label:'10 m 風向',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['wind_direction_10m_deg']};
  layerConfig['wind_speed_925hpa_m_s']={label:'925 hPa 風場（約 1.2 km 高）',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['wind_speed_925hpa_m_s']};
  layerConfig['wind_direction_925hpa_deg']={label:'925 hPa 風向',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['wind_direction_925hpa_deg']};
  layerConfig['wind_speed_850hpa_m_s']={label:'850 hPa 風場（約 1.5 km 高）',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['wind_speed_850hpa_m_s']};
  layerConfig['wind_direction_850hpa_deg']={label:'850 hPa 風向',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['wind_direction_850hpa_deg']};
  layerConfig['wind_speed_700hpa_m_s']={label:'700 hPa 風場（約 3 km 高）',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['wind_speed_700hpa_m_s']};
  layerConfig['wind_direction_700hpa_deg']={label:'700 hPa 風向',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['wind_direction_700hpa_deg']};
  layerConfig['temperature_925hpa_c']={label:'925 hPa 氣溫（約 1.2 km 高）',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['temperature_925hpa_c']};
  layerConfig['temperature_850hpa_c']={label:'850 hPa 氣溫（約 1.5 km 高）',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['temperature_850hpa_c']};
  layerConfig['temperature_700hpa_c']={label:'700 hPa 氣溫（約 3 km 高）',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['temperature_700hpa_c']};
  layerConfig['temperature_2m_c']={label:'2 m 氣溫',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['temperature_2m_c']};
  layerConfig['relative_humidity_2m_percent']={label:'2 m 相對濕度',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['relative_humidity_2m_percent']};
  layerConfig['precip_total_mm']={label:'累積降水',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['precip_total_mm']};
  layerConfig['shortwave_flux_w_m2']={label:'地表淨短波輻射',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['shortwave_flux_w_m2']};
  layerConfig['aerosol_optical_depth_550nm']={label:'AOD 550 nm',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['aerosol_optical_depth_550nm']};
  layerConfig['pm2_5_ug_m3']={label:'PM2.5',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['pm2_5_ug_m3']};
  layerConfig['nighttime_lights_radiance_nw_cm2_sr']={label:'夜間燈光',...window.WeatherMapPalette.LAYER_RENDER_CONFIG['nighttime_lights_radiance_nw_cm2_sr']};

  // CL-UI-126 (owner report): ?region=tw opened the map zoomed out over all of
  // East Asia. A region entry now lands on its own opening camera, applied ONLY
  // while the URL carries no explicit camera (no ?focus=, no ?spot=), so deep
  // links keep owning the camera exactly as before. Japan 36.2N/138.2E z6, US
  // mainland 39N/-98W z3.5, Alaska 64N/-152W z3.5, Hawaii 20.7N/-156.3W z6.5
  // keep their centre+zoom cameras (CL-UI-123 leaves them untouched).
  //
  // CL-UI-123 (owner report + refinement): the tw camera is a BOUNDS camera,
  // not centre+zoom. 23.7N/120.96E z7.5 clipped 富貴角 / 鵝鑾鼻 and left 澎湖 /
  // 金門 / 馬祖 entirely off-screen, so "Taiwan" was not visible on first
  // paint. The box is DERIVED from the six coverage points (not hand-typed)
  // and expanded 8% per side on each axis, so every island sits clear of the
  // frame edge instead of exactly on it — with the same expansion on all four
  // sides, so the island stays visually centred and the box is never biased
  // toward the mainland. The same routine backs the 「重設視角」 button and
  // layout changes.
  const TW_COVERAGE_POINTS = [
    { name: '鵝鑾鼻', lat: 21.90, lon: 120.85 },
    { name: '富貴角', lat: 25.30, lon: 121.53 },
    { name: '澎湖', lat: 23.57, lon: 119.58 },
    { name: '金門', lat: 24.44, lon: 118.37 },
    { name: '馬祖', lat: 26.16, lon: 119.95 },
    { name: '蘭嶼', lat: 22.05, lon: 121.55 }
  ];
  // 8% of each axis' span added on every side (so +16% of span per axis).
  const REGION_BOUNDS_MARGIN = 0.08;
  function coverageBounds(points, marginRatio = REGION_BOUNDS_MARGIN) {
    if (!Array.isArray(points) || !points.length) return null;
    let west = Infinity, east = -Infinity, south = Infinity, north = -Infinity;
    for (const p of points) {
      const lat = Number(p && p.lat), lon = Number(p && p.lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;
      west = Math.min(west, lon); east = Math.max(east, lon);
      south = Math.min(south, lat); north = Math.max(north, lat);
    }
    if (!(east > west) || !(north > south)) return null;
    const ratio = Number.isFinite(marginRatio) ? Math.max(0, marginRatio) : 0;
    const padLon = (east - west) * ratio;
    const padLat = (north - south) * ratio;
    const round = (v) => Math.round(v * 1e4) / 1e4;
    return [[round(west - padLon), round(south - padLat)], [round(east + padLon), round(north + padLat)]];
  }
  const TW_CAMERA_BOUNDS = coverageBounds(TW_COVERAGE_POINTS);
  const REGION_CAMERA_DEFAULTS = {
    tw: { bounds: TW_CAMERA_BOUNDS },
    jp: { center: [36.2, 138.2], zoom: 6 },
    us: { center: [39, -98], zoom: 3.5 },
    ak: { center: [64, -152], zoom: 3.5 },
    hi: { center: [20.7, -156.3], zoom: 6.5 }
  };
  // Bounds cameras never zoom past this: portrait 393×852 already fits the tw
  // box around z5.9, so the cap only prevents a degenerate container from
  // over-zooming into the Taiwan Strait.
  const REGION_BOUNDS_MAX_ZOOM = 9;
  // Padding shared by the tw fit: the 28px edge margin matches
  // applyCameraLimits / setViewBbox, the 80px bottom band reserves the
  // timeline dock, and the spot-list side panel is measured live.
  const CAMERA_PADDING = 28;
  const CAMERA_PADDING_BOTTOM = 80;
  const SPOT_PANEL_GAP = 12;
  function desktopShell() {
    try {
      return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
        && window.matchMedia('(min-width:769px) and (min-height:769px)').matches;
    } catch (_) { return false; }
  }
  // Live width of the desktop 景點列表 sidebar (#wm-side, .wm-side: 280px on
  // the right). 0 when the panel is absent, collapsed, hidden or we are on
  // the mobile shell (where it is a bottom sheet outside the map column).
  function spotPanelWidth() {
    try {
      if (typeof document === 'undefined' || !desktopShell()) return 0;
      const el = document.getElementById('wm-side');
      if (!el || el.hidden) return 0;
      const cs = typeof window !== 'undefined' && window.getComputedStyle
        ? window.getComputedStyle(el) : null;
      if (cs && (cs.display === 'none' || cs.visibility === 'hidden')) return 0;
      const rect = el.getBoundingClientRect();
      const width = rect && Number.isFinite(rect.width) ? rect.width : 0;
      return width > 0 ? width : 0;
    } catch (_) { return 0; }
  }
  // Layout-aware padding for the region bounds camera:
  //   {top:28, left:28, bottom:80,
  //    right:28 + (#wm-side width ? #wm-side width + 12 : 0)}
  // The right padding is capped at 45% of the map width so a narrow desktop
  // column can never squeeze the box into an unreadable sliver.
  function regionCameraPadding() {
    let right = CAMERA_PADDING;
    const panelWidth = spotPanelWidth();
    if (panelWidth > 0) right += panelWidth + SPOT_PANEL_GAP;
    let bottom = CAMERA_PADDING_BOTTOM;
    try {
      const host = typeof document !== 'undefined' ? document.getElementById('weather-basemap') : null;
      const mapWidth = host && host.clientWidth ? host.clientWidth : 0;
      const mapHeight = host && host.clientHeight ? host.clientHeight : 0;
      if (mapWidth > 0) right = Math.min(right, Math.round(mapWidth * 0.45));
      // A landscape phone gets a ~120px map column: reserving 80+28px there
      // would leave a degenerate fit (padding larger than the container), so
      // the reserved bands are scaled down together while at least 40% of the
      // height stays for the box. Tall/portrait layouts keep the full 80px.
      if (mapHeight > 0) {
        const reserved = CAMERA_PADDING + bottom;
        const maxReserved = Math.round(mapHeight * 0.6);
        if (reserved > maxReserved) {
          const scale = maxReserved / reserved;
          bottom = Math.max(6, Math.round(bottom * scale));
        }
      }
    } catch (_) { /* no host → keep the measured padding */ }
    return { top: CAMERA_PADDING, bottom, left: CAMERA_PADDING, right };
  }
  // [[west,south],[east,north]] in [lng,lat] → the runtime's {leftlon,...} bbox.
  function regionBoundsBbox(bounds) {
    if (!Array.isArray(bounds) || bounds.length !== 2) return null;
    const sw = bounds[0], ne = bounds[1];
    if (!Array.isArray(sw) || !Array.isArray(ne)) return null;
    const view = {
      leftlon: Number(sw[0]), bottomlat: Number(sw[1]),
      rightlon: Number(ne[0]), toplat: Number(ne[1])
    };
    return window.WeatherMapRegions.normalizeBbox(view);
  }
  function regionCameraDefault(regionId) {
    return Object.prototype.hasOwnProperty.call(REGION_CAMERA_DEFAULTS, regionId)
      ? REGION_CAMERA_DEFAULTS[regionId] : null;
  }
  function urlHasExplicitCamera() {
    try {
      const sp = new URLSearchParams(window.location.search);
      // A ?spot= deep link and an explicit ?focus= camera both keep their own
      // camera; a bare ?region=tw has neither and gets the region bounds fit.
      // This page has no MapLibre Hash plugin and never reads the URL fragment
      // for camera state (CL-WG-09), so there is no hash restore path that
      // could resurrect a stale camera.
      return sp.has('focus') || sp.has('spot');
    } catch (_) { return false; }
  }
  // Remember the camera the region default landed on, so a later layout change
  // (rotation / resize / panel toggle) can tell "still on the home view" from
  // "the user picked their own view" without guessing from bounds.
  function rememberRegionHomeCamera() {
    state.regionHomeCamera = null;
    if (!(state.mapReady && state.map)) return;
    try {
      const c = state.map.getCenter();
      state.regionHomeCamera = { lng: c.lng, lat: c.lat, zoom: state.map.getZoom() };
    } catch (_) { /* best effort */ }
  }
  function isAtRegionHomeCamera() {
    const home = state.regionHomeCamera;
    if (!home || !(state.mapReady && state.map)) return false;
    try {
      const c = state.map.getCenter();
      return Math.abs(c.lng - home.lng) < 1e-4
        && Math.abs(c.lat - home.lat) < 1e-4
        && Math.abs(state.map.getZoom() - home.zoom) < 0.02;
    } catch (_) { return false; }
  }
  // Land the opening camera on the region default (and mirror it into
  // state.view so the canvas fallback draws the same area). No-op when the
  // URL carries an explicit camera, unless {force:true} (reset button /
  // layout re-fit). This is the ONE camera routine: the tw fitBounds, the
  // 「重設視角」 button and the resize/panel handlers all run through it.
  function applyRegionDefaultCamera({ force = false, animate = false } = {}) {
    if (!force && urlHasExplicitCamera()) return false;
    const cam = regionCameraDefault(state.region);
    if (!cam) return false;
    if (cam.bounds) {
      const view = regionBoundsBbox(cam.bounds);
      if (view) state.view = view;
      if (state.mapReady && state.map && typeof state.map.fitBounds === 'function') {
        state.map.fitBounds(cam.bounds, {
          padding: regionCameraPadding(),
          duration: animate ? 450 : 0,
          maxZoom: REGION_BOUNDS_MAX_ZOOM
        });
        // An animated fit has not landed yet — recording the home camera now
        // would store the animation's starting point and a later rotation would
        // think the user had moved the map. Record it when the move ends.
        if (animate) {
          try { state.map.once('moveend', rememberRegionHomeCamera); }
          catch (_) { rememberRegionHomeCamera(); }
          return true;
        }
        // CL-CDP-CI-1: do NOT hard-floor the zoom here — forcing 7 cropped the
        // six-island fit (CL-UI-123). The re-fit runs from the load handler
        // instead, after the container has a real size.
      }
      try {
        const box = state.map && state.map.getContainer ? state.map.getContainer().getBoundingClientRect() : null;
        state.__camSettle = {at: Date.now(), source: 'region-default',
          zoom: state.map && state.map.getZoom ? state.map.getZoom() : null,
          w: box ? Math.round(box.width) : null, h: box ? Math.round(box.height) : null};
      } catch (_) { /* diag is best-effort */ }
      rememberRegionHomeCamera();
      return true;
    }
    try {
      // REGION_CAMERA_DEFAULTS centres are [lat, lon]; focusBboxFromCamera
      // takes (lat, lon, zoom) — order matters.
      const bbox = window.WeatherMapDeepLink.focusBboxFromCamera(cam.center[0], cam.center[1], cam.zoom);
      const view = bbox ? window.WeatherMapRegions.normalizeBbox(bbox) : null;
      if (view) state.view = view;
    } catch (_) { /* bbox mirror is best-effort */ }
    if (state.mapReady && state.map) {
      // REGION_CAMERA_DEFAULTS stores [lat, lon]; MapLibre's center is
      // [lng, lat]. Passing it through unswapped threw
      // 'Invalid LngLat latitude value' and the camera never landed, so
      // ?region=tw opened on the whole of East Asia.
      state.map.jumpTo({ center: [cam.center[1], cam.center[0]], zoom: cam.zoom });
    }
    rememberRegionHomeCamera();
    return true;
  }
  // CL-UI-123: padding is measured from the live layout, so every layout
  // change must re-fit — but only while the camera is still parked on the
  // region default. A user camera (pan/zoom) or a ?spot= deep link is never
  // yanked back by a rotation.
  function syncRegionViewForLayout() {
    if (!(state.mapReady && state.map)) return false;
    if (!isAtRegionHomeCamera()) return false;
    return applyRegionDefaultCamera({ force: true });
  }
  // The spot-list sidebar can be shown/hidden without a viewport resize (the
  // map column then changes width), so watch its class/style and re-fit.
  function observeSpotPanelLayout() {
    if (typeof MutationObserver === 'undefined' || typeof document === 'undefined') return false;
    const panel = document.getElementById('wm-side');
    if (!panel) return false;
    let pending = false;
    const schedule = () => {
      if (pending) return;
      pending = true;
      const run = () => { pending = false; syncRegionViewForLayout(); };
      if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
        window.requestAnimationFrame(run);
      } else { run(); }
    };
    new MutationObserver(schedule).observe(panel, {
      attributes: true, attributeFilter: ['class', 'style', 'hidden']
    });
    return true;
  }

  const state = {
    data:null,
    qc:null,
    iconData:null,
    iconQc:null,
    cwaData:null,
    cwaQc:null,
    jmaData:null,
    jmaQc:null,
    himawariData:null,
    himawariQc:null,
    camsData:null,
    camsQc:null,
    viirsData:null,
    viirsQc:null,
    modelMode:'auto',
    region:'tw',
    coverage:{spots:[]},
    frameIndex:0,
    // CL-WG-18: the timeline opens anchored to the frame nearest "now".
    // Any manual navigation (slider drag, prev/next, playback) sets this
    // flag so the anchor never fights the user's rewind.
    frameAnchorTouched:false,
    // CL-WG-18: honest QC — true only when draw() actually painted the layer.
    lastDataRendered:false,
    // CL-UI-109 (P2-4): 欄位繪製當下的真實畫布 alpha 複核（見 canvasHasFieldPaint）
    lastCanvasPainted:false,
    layer:'low_cloud_percent',
    spotId:'',
    opportunityId:'',
    view:null,
    // CL-UI-123: the camera the region default landed on ({lng,lat,zoom}), so
    // a layout change can re-fit only while the view is still the home view.
    regionHomeCamera:null,
    weatherOpacity:0.62,
    windVectors:false,
    legendExpanded:false,
    windVectorTouched:false,
    lastWindVectorCount:0,
    // CL-WG-20: particle-flow animation (Windy-style), default OFF for
    // battery/performance; only runs while a wind-direction layer is active.
    windParticles:false,
    particleCanvas:null,
    particleCtx:null,
    particleRaf:null,
    particleLastTs:null,
    particleFieldKey:null,
    particleFrameSeq:null,
    particleField:null,
    // CL-WG-22: u/v vector sidecars are fetched ONLY when the particle switch
    // is turned on. Map<cacheKey, sidecar-object|'failed'>, FIFO-capped so a
    // long session cannot accumulate every region's sidecar.
    windUvSidecars:new Map(),
    windUvSidecarState:'idle',
    timelinePlaying:false,
    timelineTimer:null,
    // CL-UI-108 (owner): the "current data-source coverage" outline drawn by
    // drawProviderBoundary() is an internal/debug aid users do not need.
    // Removed from the default render; kept behind an opt-in switch in the
    // ⓘ data dialog (default OFF) so debugging the regional-model bboxes
    // still works without any change to the drawn map.
    showCoverageOutline:false,
    spotHitTargets:[],
    pngManifest:null,
    pngImages:new Map(),
    map:null,
    mapReady:false,
    basemapStatus:'loading',
    source:'loading',
    coverageSource:'loading',
    // CL-WG-19: parsed URL deep-link entry params + the keys that came from
    // the URL (kept across region switches only while the URL region wins).
    deepLink:{region:null,spot:null,layer:null,subject:null,focus:null,urlKeys:[],hasAny:false},
    deepLinkFromUrl:false,
    deepLinkSpotApplied:false
  };

  const $ = id => document.getElementById(id);
  const canvas = $('weather-canvas');
  const ctx = canvas.getContext('2d');

  function setBasemapStatus(status,message){
    state.basemapStatus=status;
    const host=$('basemap-status');
    if(!host) return;
    host.textContent=message;
    host.className=`basemap-status ${status}`;
  }

  function normalizeViewBbox(bbox){
    if(!bbox) return null;
    const leftlon=Number(bbox.leftlon ?? bbox.west);
    const rightlon=Number(bbox.rightlon ?? bbox.east);
    const bottomlat=Number(bbox.bottomlat ?? bbox.south);
    const toplat=Number(bbox.toplat ?? bbox.north);
    if(![leftlon,rightlon,bottomlat,toplat].every(Number.isFinite)) return null;
    if(rightlon<=leftlon || toplat<=bottomlat) return null;
    return {leftlon,rightlon,bottomlat,toplat};
  }

  function buildPhotographyCompositeGrid(bbox,requestedSpacingKm=5,maxCells=40000){
    const view=normalizeViewBbox(bbox);
    if(!view) return null;
    const requested=Math.max(2,Math.min(20,Number(requestedSpacingKm)||5));
    const midLat=(view.bottomlat+view.toplat)/2;
    const kmPerLatDeg=111.32;
    const kmPerLonDeg=Math.max(1,kmPerLatDeg*Math.cos(midLat*Math.PI/180));
    const latKm=(view.toplat-view.bottomlat)*kmPerLatDeg;
    const lonKm=(view.rightlon-view.leftlon)*kmPerLonDeg;
    let effective=requested;
    let rows=Math.max(2,Math.ceil(latKm/effective)+1);
    let cols=Math.max(2,Math.ceil(lonKm/effective)+1);
    if(rows*cols>maxCells){
      effective*=Math.sqrt((rows*cols)/maxCells);
      rows=Math.max(2,Math.ceil(latKm/effective)+1);
      cols=Math.max(2,Math.ceil(lonKm/effective)+1);
      while(rows*cols>maxCells){
        effective*=1.01;
        rows=Math.max(2,Math.ceil(latKm/effective)+1);
        cols=Math.max(2,Math.ceil(lonKm/effective)+1);
      }
    }
    const latStep=(view.toplat-view.bottomlat)/(rows-1);
    const lonStep=(view.rightlon-view.leftlon)/(cols-1);
    return {
      bbox:view,rows,cols,cell_count:rows*cols,
      requested_spacing_km:requested,
      effective_lat_spacing_km:latStep*kmPerLatDeg,
      effective_lon_spacing_km:lonStep*kmPerLonDeg,
      mid_latitude_deg:midLat,
      latitudes:Array.from({length:rows},(_,i)=>view.toplat-i*latStep),
      longitudes:Array.from({length:cols},(_,i)=>view.leftlon+i*lonStep)
    };
  }

  // Tiering spec (specs/v2/DATA_SOURCE_TIERING_SPEC.md): the score's
  // components are selected per field, not per dataset. CWA WRF 3 km is the
  // SHORT_HQ source for 0-12 h but only publishes wind (no cloud layers or
  // visibility), so wind takes CWA whenever the target frame is inside the
  // CWA lead window and the remaining components stay on the GFS bundle.
  // No spatial stitching is involved: both bundles fully cover the render
  // grid, and provenance records the actual source per component.
  function photographyComponentDataset(key, targetValidTime){
    const t=targetValidTime || baseFrame()?.valid_time_utc;
    const cwa=state.cwaData;
    if(t && cwa?.fields?.[key] && (cwa.frames||[]).some(f=>f.valid_time_utc===t)) return cwa;
    return state.data;
  }

  function photographyProviderName(data){
    if(data===state.cwaData) return 'CWA WRF';
    if(data===state.jmaData) return 'JMA MSM';
    if(data===state.iconData) return 'ICON Global';
    if(data===state.data) return 'GFS';
    return 'unknown';
  }

  function buildPhotographyComponentProvenance(key,targetValidTime,toleranceMinutes=90){
    const data=photographyComponentDataset(key,targetValidTime);
    if(!data?.fields?.[key]) return {field:key,provider:photographyProviderName(data),status:'missing_field'};
    const frames=data.frames || [];
    if(!frames.length || !targetValidTime) return {field:key,provider:photographyProviderName(data),status:'missing_time'};
    const targetMs=Date.parse(targetValidTime);
    let best=null;
    for(const frame of frames){
      const sourceMs=Date.parse(frame.valid_time_utc);
      if(!Number.isFinite(sourceMs)||!Number.isFinite(targetMs)) continue;
      const offset=Math.round((sourceMs-targetMs)/60000);
      if(!best || Math.abs(offset)<Math.abs(best.offset)) best={frame,offset};
    }
    const base={
      field:key,provider:photographyProviderName(data),
      target_valid_time_utc:targetValidTime,
      temporal_tolerance_minutes:toleranceMinutes,
      source_grid:{rows:data.grid?.rows||0,cols:data.grid?.cols||0},
      interpolation:'bilinear',outside_source_bbox:'missing'
    };
    if(!best || Math.abs(best.offset)>toleranceMinutes) return {...base,status:'missing_time'};
    return {...base,source_valid_time_utc:best.frame.valid_time_utc,
      temporal_offset_minutes:best.offset,status:'ok'};
  }

  function photographyFrameForProvenance(data,provenance){
    if(!data || provenance?.status!=='ok') return null;
    return data.frames?.find(frame=>frame.valid_time_utc===provenance.source_valid_time_utc) || null;
  }

  function photographyDecodedValues(data,key,frame){
    const encoded=frame?.values?.[key];
    return encoded ? encoded.map(value=>decodeValue(key,value,data)) : [];
  }

  function photographyBilinearValue(data,values,point){
    const lons=data?.grid?.longitudes,lats=data?.grid?.latitudes;
    if(!lons?.length || !lats?.length || !values?.length) return {status:'insufficient_neighbors',value:null};
    const bbox=normalizeViewBbox(data.bbox);
    if(bbox && (point.lon<bbox.leftlon || point.lon>bbox.rightlon ||
      point.lat<bbox.bottomlat || point.lat>bbox.toplat)) return {status:'outside_bbox',value:null};
    const bracket=(arr,v)=>{
      const asc=arr[0]<=arr[arr.length-1];
      const ordered=asc?arr:[...arr].reverse();
      if(v<ordered[0] || v>ordered[ordered.length-1]) return null;
      let hi=1;
      while(hi<ordered.length && v>ordered[hi]) hi++;
      if(hi>=ordered.length) hi=ordered.length-1;
      const lo=Math.max(0,hi-1);
      return {lo:asc?lo:arr.length-1-lo,hi:asc?hi:arr.length-1-hi,a0:ordered[lo],a1:ordered[hi]};
    };
    const bx=bracket(lons,point.lon),by=bracket(lats,point.lat);
    if(!bx||!by) return {status:'outside_bbox',value:null};
    const idx=(r,c)=>r*data.grid.cols+c;
    const q00=values[idx(by.lo,bx.lo)],q10=values[idx(by.lo,bx.hi)];
    const q01=values[idx(by.hi,bx.lo)],q11=values[idx(by.hi,bx.hi)];
    if([q00,q10,q01,q11].some(value=>!Number.isFinite(value))) return {status:'insufficient_neighbors',value:null};
    const wx=bx.a1===bx.a0?0:(point.lon-bx.a0)/(bx.a1-bx.a0);
    const wy=by.a1===by.a0?0:(point.lat-by.a0)/(by.a1-by.a0);
    return {status:'ok',value:bilinearValue(q00,q10,q01,q11,wx,wy)};
  }

  function resamplePhotographyComponent(key,targetGrid,targetValidTime,toleranceMinutes=90){
    const provenance=buildPhotographyComponentProvenance(key,targetValidTime,toleranceMinutes);
    const data=photographyComponentDataset(key,targetValidTime);
    const frame=photographyFrameForProvenance(data,provenance);
    const values=photographyDecodedValues(data,key,frame);
    const out=new Array(targetGrid?.cell_count||0).fill(null);
    const statusCounts={ok:0,missing_field:0,missing_time:0,outside_bbox:0,insufficient_neighbors:0};
    if(provenance.status!=='ok'){
      statusCounts[provenance.status]=out.length;
      return {values:out,provenance,status_counts:statusCounts};
    }
    for(let r=0;r<targetGrid.rows;r++){
      for(let c=0;c<targetGrid.cols;c++){
        const sample=photographyBilinearValue(data,values,{lat:targetGrid.latitudes[r],lon:targetGrid.longitudes[c]});
        out[r*targetGrid.cols+c]=sample.value;
        statusCounts[sample.status]=(statusCounts[sample.status]||0)+1;
      }
    }
    return {values:out,provenance,status_counts:statusCounts};
  }

  function photographyGeometrySamplePoints(item,op){
    const g=item?.geometry;
    if(!g) return [];
    if(g.type==='point'){
      const lat=Number(g.lat),lon=Number(g.lon);
      return [lat,lon].every(Number.isFinite)?[{lat,lon}]:[];
    }
    if(g.type==='bbox'){
      const west=Number(g.west),east=Number(g.east),south=Number(g.south),north=Number(g.north);
      if(![west,east,south,north].every(Number.isFinite)) return [];
      return [
        {lat:(south+north)/2,lon:(west+east)/2},
        {lat:south,lon:west},{lat:south,lon:east},{lat:north,lon:west},{lat:north,lon:east}
      ];
    }
    if(g.type==='polygon' || g.type==='corridor'){
      const pts=(g.coordinates||[]).map(([lon,lat])=>({lat:Number(lat),lon:Number(lon)}))
        .filter(p=>Number.isFinite(p.lat)&&Number.isFinite(p.lon));
      if(pts.length<=12) return pts;
      const step=(pts.length-1)/11;
      return Array.from({length:12},(_,i)=>pts[Math.round(i*step)]);
    }
    if(g.type==='sector'){
      const origin=geometryOrigin(g,op);
      if(!origin) return [];
      const arc=resolvedSectorArc(g);
      if(!arc) return [];
      const bearings=sectorBearings(arc.start,arc.end);
      const min=Number(g.min_range_km||0),max=Number(g.max_range_km||0);
      const range=min+(max-min)*.65;
      const sampled=bearings.length<=11?bearings:Array.from({length:11},(_,i)=>bearings[Math.round(i*(bearings.length-1)/10)]);
      return [origin,...sampled.map(b=>destination(origin.lat,origin.lon,b,range))];
    }
    return [];
  }

  function photographyNativePointSample(point,key,targetValidTime,toleranceMinutes=90){
    const provenance=buildPhotographyComponentProvenance(key,targetValidTime,toleranceMinutes);
    const data=photographyComponentDataset(key,targetValidTime);
    const frame=photographyFrameForProvenance(data,provenance);
    if(provenance.status!=='ok') return {value:null,status:provenance.status,provenance};
    const values=photographyDecodedValues(data,key,frame);
    const sample=photographyBilinearValue(data,values,point);
    return {value:sample.value,status:sample.status,provenance:{...provenance,status:sample.status}};
  }

  function photographyNativeMetricSummary(points,key,targetValidTime){
    const samples=(points||[]).map(point=>photographyNativePointSample(point,key,targetValidTime));
    const values=samples.map(x=>x.value).filter(Number.isFinite);
    return {
      mean:values.length?values.reduce((a,b)=>a+b,0)/values.length:null,
      min:values.length?Math.min(...values):null,max:values.length?Math.max(...values):null,
      count:values.length,requested_count:samples.length,samples
    };
  }

  function cloudSeaNativeDiagnostic(op,targetValidTime=baseFrame()?.valid_time_utc){
    if(!op || !targetValidTime) return null;
    const cameras=(op.camera_zones||[]).map(c=>({lat:Number(c.lat),lon:Number(c.lon)}))
      .filter(p=>Number.isFinite(p.lat)&&Number.isFinite(p.lon));
    const valley=(op.environment_geometries||[]).flatMap(item=>photographyGeometrySamplePoints(item,op));
    const cameraLow=photographyNativeMetricSummary(cameras,'low_cloud_percent',targetValidTime);
    const valleyLow=photographyNativeMetricSummary(valley,'low_cloud_percent',targetValidTime);
    const cameraVis=photographyNativeMetricSummary(cameras,'visibility_km',targetValidTime);
    const valleyRh=photographyNativeMetricSummary(valley,'relative_humidity_2m_percent',targetValidTime);
    const cameraRain=photographyNativeMetricSummary(cameras,'precip_rate_mm_h',targetValidTime);
    // Cloud-sea role separation is essential: no score unless both the
    // camera and valley have native-grid low-cloud evidence.
    if(!Number.isFinite(cameraLow.mean)||!Number.isFinite(valleyLow.mean)){
      return {kind:'photography_environment_diagnostic',mode:'cloudsea_fog',score:null,
        status:'insufficient_role_evidence',canonical_opportunity_score:false,
        metrics:{cameraLow,valleyLow,cameraVis,valleyRh,cameraRain}};
    }
    const terms=[
      [Number.isFinite(cameraVis.mean)?Math.max(0,Math.min(1,cameraVis.mean/20)):null,.28],
      [1-Math.max(0,Math.min(1,cameraLow.mean/80)),.25],
      [Math.max(0,Math.min(1,valleyLow.mean/85)),.30],
      [Number.isFinite(valleyRh.mean)?Math.max(0,Math.min(1,valleyRh.mean/100)):null,.10],
      [Number.isFinite(cameraRain.mean)?1-Math.max(0,Math.min(1,cameraRain.mean/2)):null,.07]
    ].filter(([v])=>Number.isFinite(v));
    const available=terms.reduce((sum,t)=>sum+t[1],0);
    const score=available>=.60?100*terms.reduce((sum,t)=>sum+t[0]*t[1],0)/available:null;
    return {kind:'photography_environment_diagnostic',mode:'cloudsea_fog',score,
      status:score==null?'insufficient_weight_coverage':'ok',
      effective_weight_coverage:available,minimum_weight_coverage:.60,
      canonical_opportunity_score:false,metrics:{cameraLow,valleyLow,cameraVis,valleyRh,cameraRain}};
  }

  function mountainNativeDiagnostic(op,targetValidTime=baseFrame()?.valid_time_utc){
    if(!op || !targetValidTime) return null;
    const cameras=(op.camera_zones||[]).map(c=>({lat:Number(c.lat),lon:Number(c.lon)}))
      .filter(p=>Number.isFinite(p.lat)&&Number.isFinite(p.lon));
    const subjects=(op.subject_geometries||[]).flatMap(item=>photographyGeometrySamplePoints(item,op));
    const cameraVis=photographyNativeMetricSummary(cameras,'visibility_km',targetValidTime);
    const subjectVis=photographyNativeMetricSummary(subjects,'visibility_km',targetValidTime);
    const cameraLow=photographyNativeMetricSummary(cameras,'low_cloud_percent',targetValidTime);
    const subjectLow=photographyNativeMetricSummary(subjects,'low_cloud_percent',targetValidTime);
    const cameraRain=photographyNativeMetricSummary(cameras,'precip_rate_mm_h',targetValidTime);
    const cameraWind=photographyNativeMetricSummary(cameras,'wind_speed_10m_m_s',targetValidTime);
    // A mountain-view diagnostic needs both a valid camera position and
    // explicit subject-direction geometry; do not substitute the whole map.
    if(!cameras.length || !subjects.length || !Number.isFinite(cameraVis.mean) || !Number.isFinite(subjectVis.mean)){
      return {kind:'photography_environment_diagnostic',mode:'mountain_view',score:null,
        status:'insufficient_role_evidence',canonical_opportunity_score:false,
        directional_subject_required:true,
        metrics:{cameraVis,subjectVis,cameraLow,subjectLow,cameraRain,cameraWind}};
    }
    const clearSight=Math.min(
      Math.max(0,Math.min(1,cameraVis.mean/30)),
      Math.max(0,Math.min(1,subjectVis.mean/30))
    );
    const subjectCloud=Number.isFinite(subjectLow.mean)?1-Math.max(0,Math.min(1,subjectLow.mean/70)):null;
    const cameraCloud=Number.isFinite(cameraLow.mean)?1-Math.max(0,Math.min(1,cameraLow.mean/70)):null;
    const cloudClear=Number.isFinite(subjectCloud)&&Number.isFinite(cameraCloud)?Math.min(subjectCloud,cameraCloud):subjectCloud??cameraCloud;
    const terms=[
      [clearSight,.45],[cloudClear,.25],
      [Number.isFinite(cameraRain.mean)?1-Math.max(0,Math.min(1,cameraRain.mean/1.5)):null,.18],
      [Number.isFinite(cameraWind.mean)?1-Math.max(0,Math.min(1,cameraWind.mean/15)):null,.12]
    ].filter(([v])=>Number.isFinite(v));
    const available=terms.reduce((sum,t)=>sum+t[1],0);
    const score=available>=.60?100*terms.reduce((sum,t)=>sum+t[0]*t[1],0)/available:null;
    return {kind:'photography_environment_diagnostic',mode:'mountain_view',score,
      status:score==null?'insufficient_weight_coverage':'ok',
      effective_weight_coverage:available,minimum_weight_coverage:.60,
      canonical_opportunity_score:false,directional_subject_required:true,
      metrics:{cameraVis,subjectVis,cameraLow,subjectLow,cameraRain,cameraWind}};
  }

  function solarPositionUtc(validTime,lat,lon){
    const date=new Date(validTime);
    if(!Number.isFinite(date.getTime()) || !Number.isFinite(lat) || !Number.isFinite(lon)) return null;
    const rad=Math.PI/180,deg=180/Math.PI;
    const jd=date.getTime()/86400000+2440587.5;
    const n=jd-2451545.0;
    const L=(280.46+0.9856474*n)%360;
    const g=(357.528+0.9856003*n)%360;
    const lambda=(L+1.915*Math.sin(g*rad)+0.020*Math.sin(2*g*rad))*rad;
    const epsilon=(23.439-0.0000004*n)*rad;
    const ra=Math.atan2(Math.cos(epsilon)*Math.sin(lambda),Math.cos(lambda))*deg;
    const dec=Math.asin(Math.sin(epsilon)*Math.sin(lambda));
    const gmst=(280.46061837+360.98564736629*(jd-2451545.0))%360;
    let hour=((gmst+lon-ra+540)%360)-180;
    hour*=rad;
    const phi=lat*rad;
    const altitude=Math.asin(Math.sin(phi)*Math.sin(dec)+Math.cos(phi)*Math.cos(dec)*Math.cos(hour));
    const azimuth=(Math.atan2(Math.sin(hour),Math.cos(hour)*Math.sin(phi)-Math.tan(dec)*Math.cos(phi))*deg+180+360)%360;
    return {azimuth_deg:azimuth,altitude_deg:altitude*deg};
  }

  function angularDistanceDeg(a,b){
    return Math.abs((((a-b)+540)%360)-180);
  }

  function bearingInsideSector(bearing,start,end,toleranceDeg=0){
    const b=((Number(bearing)%360)+360)%360,s=((Number(start)%360)+360)%360,e=((Number(end)%360)+360)%360;
    const span=(e-s+360)%360;
    const rel=(b-s+360)%360;
    return rel<=span || angularDistanceDeg(b,s)<=toleranceDeg || angularDistanceDeg(b,e)<=toleranceDeg;
  }

  function sunriseSunsetNativeDiagnostic(op,targetValidTime=baseFrame()?.valid_time_utc){
    if(!op || !targetValidTime) return null;
    const cameras=(op.camera_zones||[]).map(c=>({lat:Number(c.lat),lon:Number(c.lon)}))
      .filter(p=>Number.isFinite(p.lat)&&Number.isFinite(p.lon));
    const sectors=(op.subject_geometries||[]).map(item=>item?.geometry)
      .filter(g=>g?.type==='sector');
    if(!cameras.length || !sectors.length){
      return {kind:'photography_environment_diagnostic',mode:'sunrise_sunset',score:null,
        status:'insufficient_role_evidence',canonical_opportunity_score:false,solar_geometry_required:true};
    }
    const camera=cameras[0];
    const solar=solarPositionUtc(targetValidTime,camera.lat,camera.lon);
    const directional=solar && sectors.some(g=>bearingInsideSector(solar.azimuth_deg,g.azimuth_start_deg,g.azimuth_end_deg,8));
    // Restrict this diagnostic to the photographic twilight/sun-near-horizon window.
    const horizon=solar && solar.altitude_deg>=-12 && solar.altitude_deg<=8;
    if(!solar || !directional || !horizon){
      return {kind:'photography_environment_diagnostic',mode:'sunrise_sunset',score:null,
        status:!horizon?'outside_solar_window':'solar_direction_mismatch',
        canonical_opportunity_score:false,solar_geometry_required:true,solar};
    }
    const sky=sectors.flatMap(g=>photographyGeometrySamplePoints({geometry:g},op));
    const low=photographyNativeMetricSummary(sky,'low_cloud_percent',targetValidTime);
    const mid=photographyNativeMetricSummary(sky,'mid_cloud_percent',targetValidTime);
    const high=photographyNativeMetricSummary(sky,'high_cloud_percent',targetValidTime);
    const vis=photographyNativeMetricSummary(cameras,'visibility_km',targetValidTime);
    const rain=photographyNativeMetricSummary(cameras,'precip_rate_mm_h',targetValidTime);
    const target=(value,ideal,width)=>Number.isFinite(value)?Math.max(0,1-Math.abs(value-ideal)/width):null;
    const terms=[
      [Number.isFinite(low.mean)?1-Math.max(0,Math.min(1,low.mean/80)):null,.15],
      [target(mid.mean,35,50),.20],[target(high.mean,55,55),.35],
      [Number.isFinite(vis.mean)?Math.max(0,Math.min(1,vis.mean/25)):null,.20],
      [Number.isFinite(rain.mean)?1-Math.max(0,Math.min(1,rain.mean/2)):null,.10]
    ].filter(([v])=>Number.isFinite(v));
    const available=terms.reduce((sum,t)=>sum+t[1],0);
    const score=available>=.60?100*terms.reduce((sum,t)=>sum+t[0]*t[1],0)/available:null;
    return {kind:'photography_environment_diagnostic',mode:'sunrise_sunset',score,
      status:score==null?'insufficient_weight_coverage':'ok',
      effective_weight_coverage:available,minimum_weight_coverage:.60,
      canonical_opportunity_score:false,solar_geometry_required:true,solar,
      metrics:{low,mid,high,vis,rain}};
  }

  function seascapeNativeDiagnostic(op,targetValidTime=baseFrame()?.valid_time_utc){
    if(!op || !targetValidTime) return null;
    const cameras=(op.camera_zones||[]).map(c=>({lat:Number(c.lat),lon:Number(c.lon)}))
      .filter(p=>Number.isFinite(p.lat)&&Number.isFinite(p.lon));
    const seaPoints=(op.subject_geometries||[]).flatMap(item=>photographyGeometrySamplePoints(item,op));
    if(!cameras.length || !seaPoints.length){
      return {kind:'photography_environment_diagnostic',mode:'seascape',score:null,
        status:'insufficient_role_evidence',canonical_opportunity_score:false,
        marine_direction_required:true,wave_data_integrated:false,tide_data_integrated:false};
    }
    const cameraVis=photographyNativeMetricSummary(cameras,'visibility_km',targetValidTime);
    const seaVis=photographyNativeMetricSummary(seaPoints,'visibility_km',targetValidTime);
    const cameraRain=photographyNativeMetricSummary(cameras,'precip_rate_mm_h',targetValidTime);
    const seaWind=photographyNativeMetricSummary(seaPoints,'wind_speed_10m_m_s',targetValidTime);
    const seaCloud=photographyNativeMetricSummary(seaPoints,'total_cloud_percent',targetValidTime);
    if(!Number.isFinite(cameraVis.mean)||!Number.isFinite(seaVis.mean)){
      return {kind:'photography_environment_diagnostic',mode:'seascape',score:null,
        status:'insufficient_role_evidence',canonical_opportunity_score:false,
        marine_direction_required:true,wave_data_integrated:false,tide_data_integrated:false,
        metrics:{cameraVis,seaVis,cameraRain,seaWind,seaCloud}};
    }
    const sight=Math.min(Math.max(0,Math.min(1,cameraVis.mean/25)),Math.max(0,Math.min(1,seaVis.mean/25)));
    const targetCloud=Number.isFinite(seaCloud.mean)?Math.max(0,1-Math.abs(seaCloud.mean-45)/55):null;
    const terms=[
      [sight,.30],
      [Number.isFinite(cameraRain.mean)?1-Math.max(0,Math.min(1,cameraRain.mean/2)):null,.25],
      [Number.isFinite(seaWind.mean)?1-Math.max(0,Math.min(1,seaWind.mean/15)):null,.20],
      [targetCloud,.25]
    ].filter(([v])=>Number.isFinite(v));
    const available=terms.reduce((sum,t)=>sum+t[1],0);
    const score=available>=.60?100*terms.reduce((sum,t)=>sum+t[0]*t[1],0)/available:null;
    return {kind:'photography_environment_diagnostic',mode:'seascape',score,
      status:score==null?'insufficient_weight_coverage':'ok',
      effective_weight_coverage:available,minimum_weight_coverage:.60,
      canonical_opportunity_score:false,marine_direction_required:true,
      wave_data_integrated:false,tide_data_integrated:false,
      limitations:['wind is not wave height','tide state is not available in this diagnostic'],
      metrics:{cameraVis,seaVis,cameraRain,seaWind,seaCloud}};
  }

  const photographyCompositeWeights = {
    overview:{
      low_cloud_percent:.22,high_cloud_percent:.18,visibility_km:.28,
      precip_rate_mm_h:.20,wind_speed_10m_m_s:.12
    }
  };

  function photographyComponentScore(key,value){
    if(!Number.isFinite(value)) return null;
    const clamp=value=>Math.max(0,Math.min(1,value));
    if(key==='low_cloud_percent') return 1-clamp(Math.abs(value-25)/75);
    if(key==='high_cloud_percent') return 1-clamp(Math.abs(value-45)/55);
    if(key==='visibility_km') return clamp(value/25);
    if(key==='precip_rate_mm_h') return 1-clamp(value/2);
    if(key==='wind_speed_10m_m_s') return 1-clamp(value/12);
    return null;
  }

  function buildPhotographyComposite(mode='overview',bbox=renderViewBbox(),targetValidTime=baseFrame()?.valid_time_utc,requestedSpacingKm=5){
    const weights=photographyCompositeWeights[mode];
    if(!weights) return null;
    const grid=buildPhotographyCompositeGrid(bbox,requestedSpacingKm);
    if(!grid || !targetValidTime) return null;
    const components={};
    for(const key of Object.keys(weights)){
      components[key]=resamplePhotographyComponent(key,grid,targetValidTime);
    }
    const values=new Array(grid.cell_count).fill(null);
    const effectiveWeightCoverage=new Array(grid.cell_count).fill(0);
    for(let i=0;i<grid.cell_count;i++){
      let weighted=0,availableWeight=0,totalWeight=0;
      for(const [key,weight] of Object.entries(weights)){
        totalWeight+=weight;
        const score=photographyComponentScore(key,components[key].values[i]);
        if(Number.isFinite(score)){
          weighted+=score*weight;
          availableWeight+=weight;
        }
      }
      effectiveWeightCoverage[i]=totalWeight?availableWeight/totalWeight:0;
      // Research boundary: do not publish a score when less than 60% of
      // the intended evidence weight is actually present at this cell.
      if(effectiveWeightCoverage[i]>=.60 && availableWeight>0){
        values[i]=100*weighted/availableWeight;
      }
    }
    return {
      mode,kind:'photography_environment_diagnostic',
      canonical_opportunity_score:false,
      target_valid_time_utc:targetValidTime,
      grid,weights,components,values,
      effective_weight_coverage:effectiveWeightCoverage,
      minimum_weight_coverage:.60
    };
  }

  function setViewBbox(bbox,{animate=false,maxZoom=13}={}){
    const view=normalizeViewBbox(bbox);
    if(!view) return false;
    state.view=view;
    if(state.mapReady && state.map){
      state.map.fitBounds(
        [[view.leftlon,view.bottomlat],[view.rightlon,view.toplat]],
        {padding:28,duration:animate?450:0,maxZoom}
      );
    }
    return true;
  }

  // CL-WG-06 視野收斂：把地圖相機限制在目前地區的資料 bbox 內。
  // maxBounds 擋住拖曳出界；minZoom 取「bbox fit 縮放」再降 0.05 級的固定值
  // （CL-WG-07：不依賴 currentZoom，放大後連按 − 仍能一路縮回完整資料範圍）；
  // maxZoom 保留景點層級細節。bbox 以外的地名與瓦片因此不會成為主要視野。
  // CL-WG-10：切換地區時，上一個地區的 maxBounds/minZoom 仍然掛在地圖上，
  // fitBounds 的目標相機會被夾回舊範圍（舊邊界外的地方名/海面佔滿畫面、
  // 新地區只出現在邊角，例：切到 hi 時整面太平洋、夏威夷群島只剩邊緣）。
  // 因此先解除舊限制再 fit；fit 當下讀取的 zoom 才是新地區的 fitZoom，
  // 並以此重設限制。preserveCamera 僅用於視窗 resize 等情境：使用者相機
  // 仍在新地區範圍內時保留原視角，不強制拉回全景。
  function applyCameraLimits({preserveCamera=false}={}){
    if(!(state.mapReady && state.map)) return;
    const bounds=window.WeatherMapRegions.cameraBounds(regionBbox());
    if(!bounds) return;
    const map=state.map;
    map.setMaxBounds(null);
    map.setMinZoom(null);
    map.setMaxZoom(null);
    const currentCenter=map.getCenter();
    const currentZoom=map.getZoom();
    map.fitBounds(bounds,{padding:28,duration:0});
    const fitZoom=map.getZoom();
    const fitted=map.getBounds();
    if(preserveCamera){
      map.jumpTo({center:currentCenter,zoom:currentZoom});
    }
    // CL-WG-10：maxBounds 不能剛好壓在地區 bbox 邊線上。MapLibre 的 maxBounds
    // 會把相機夾到「整個視窗都落在 maxBounds 之內」——fitBounds 的自然結果
    // 在寬鬆方向本來就比 bbox 寬（長寬比造成的留白），一旦 maxBounds=bbox，
    // 相機會被強迫再放大到視窗塞進 bbox 為止，bbox 邊緣反而出框（實測 jp：
    // 自然 fit zoom 3.74 可完整入鏡，setMaxBounds(bbox) 後被夾到 4.62、
    // 南北緣被裁掉）。因此以 fit 後的實際視窗為基礎、各方向再放寬其跨度的
    // 25% 當作 maxBounds：任何長寬比下 fit 相機都不會被二次夾縮，仍可平移
    // 瀏覽整個地區，且不致大幅漂出資料範圍。
    const lonPad=(fitted.getEast()-fitted.getWest())*0.25;
    const latPad=(fitted.getNorth()-fitted.getSouth())*0.25;
    // CL-UI-123: at extreme container aspect ratios (a rotated phone's ~120px
    // map column) the region fit returns bounds wider than the world. MapLibre
    // wraps such a maxBounds and yanks the camera into the Pacific (zoom 5.7,
    // centre 125E) — rotating the phone re-clipped Taiwan. Clamp to the legal
    // Web Mercator range, and drop the constraint entirely when it would cover
    // the whole world rather than impose a corrupt one.
    const mbWest=Math.max(-180,fitted.getWest()-lonPad);
    const mbEast=Math.min(180,fitted.getEast()+lonPad);
    const mbSouth=Math.max(-85,fitted.getSouth()-latPad);
    const mbNorth=Math.min(85,fitted.getNorth()+latPad);
    if(mbEast-mbWest<359.9 && mbNorth-mbSouth<170 && mbEast>mbWest && mbNorth>mbSouth){
      map.setMaxBounds([[mbWest,mbSouth],[mbEast,mbNorth]]);
    }
    const minZoom=window.WeatherMapRegions.cameraMinZoom(fitZoom);
    if(Number.isFinite(minZoom)) map.setMinZoom(minZoom);
    map.setMaxZoom(window.WeatherMapRegions.CAMERA_MAX_ZOOM);
  }

  // CL-WG-25 + CL-UI-107: 底圖行政邊界「全面」隱藏。OpenFreeMap liberty 樣式
  // 的 boundary_2 / boundary_3 / boundary_disputed 圖層（source-layer
  // "boundary"）會在海面上畫出黃色虛線（含中國沿海/省份段），與雲量配色場
  // 撞色、被誤讀成資料等值線。攝影地圖不需要任何行政區界——因此不只 disputed，
  // 只要是 boundary/admin/disputed 類圖層（不限 line 型別、不限 id 命名，
  // source-layer 也納入比對）一律 visibility:none。樣式載入後（load）與任何
  // styledata 之後都會重新套用，防範樣式遲到變異；比對成功的圖層若已是 none
  // 就跳過（冪等，避免 styledata 重入迴圈）。地形、地名標籤、道路、水系一概
  // 保留。未知樣式形狀 fail-open（不動任何圖層、不阻塞地圖）。
  // CL-UI-102 (audit F16): mobile-only basemap label-density mute — the
  // multi-script sea/water name labels stack four lines deep at 390px and
  // bleed through the translucent chips. Only sea/water LABEL symbol layers
  // are hidden, and only when the shell is mobile at load; desktop keeps
  // every label. Unknown style shapes fail-open (no-op, never blocks).
  function hideBasemapLabelNoise(map){
    try{
      // CL-UI-109 (P2-2): min(w,h)≤768 才藏海名 label（橫向手機也算行動殼）
      if(!window.matchMedia('(max-width:768px),(max-height:768px)').matches) return 0;
      const style=map.getStyle();
      if(!style || !Array.isArray(style.layers)) return 0;
      let hidden=0;
      for(const layer of style.layers){
        if(!layer || layer.type!=='symbol') continue;
        const id=String(layer.id||'');
        const src=String(layer['source-layer']||'');
        const isWaterName=/(water|sea|ocean)[_-]?name/i.test(id)||/(water|sea|ocean)[_-]?name/i.test(src)
          || /^sea|^ocean/i.test(id)|| /^sea|^ocean/i.test(src);
        if(!isWaterName) continue;
        map.setLayoutProperty(layer.id,'visibility','none');
        hidden++;
      }
      return hidden;
    }catch(err){
      console.warn('WeatherGrid label-density mute unavailable',err);
      return 0;
    }
  }
  function hideBoundaryLineLayers(map){
    try{
      const style=map.getStyle();
      if(!style || !Array.isArray(style.layers)) return 0;
      let hidden=0;
      for(const layer of style.layers){
        if(!layer) continue;
        const id=String(layer.id||'');
        const src=String(layer['source-layer']||'');
        // CL-UI-107: match by id AND source-layer, any layer type —
        // admin boundary tiles are not required to keep a "boundary*" id.
        const isBoundary=/boundary|disputed/i.test(id)
          || /admin/i.test(id)
          || src==='boundary'
          || /boundary|admin/i.test(src);
        if(!isBoundary) continue;
        // Idempotency guard: re-running after a styledata event must not
        // mutate again, or setLayoutProperty would re-trigger styledata
        // forever. A layer already 'none' is skipped.
        if(((layer.layout||{}).visibility)==='none') continue;
        map.setLayoutProperty(id,'visibility','none');
        hidden++;
      }
      return hidden;
    }catch(err){
      console.warn('WeatherGrid boundary-line hide unavailable',err);
      return 0;
    }
  }

  function renderViewBbox(){
    let v;
    if(state.mapReady && state.map){
      const b=state.map.getBounds();
      v={leftlon:b.getWest(),rightlon:b.getEast(),bottomlat:b.getSouth(),toplat:b.getNorth()};
    }else{
      v=state.view;
    }
    // CL-WG-04 render clip: never draw cells outside the active region bbox.
    const region=window.WeatherMapRegions.normalizeBbox(regionBbox());
    if(!region || !v) return v;
    const clipped={
      leftlon:Math.max(v.leftlon,region.leftlon),
      rightlon:Math.min(v.rightlon,region.rightlon),
      bottomlat:Math.max(v.bottomlat,region.bottomlat),
      toplat:Math.min(v.toplat,region.toplat)
    };
    if(clipped.rightlon<=clipped.leftlon || clipped.toplat<=clipped.bottomlat){
      // View left the region entirely; render the region bbox itself.
      return {...region};
    }
    return clipped;
  }

  function syncCanvasSize(){
    const rect=canvas.getBoundingClientRect();
    const dpr=Math.min(window.devicePixelRatio || 1,2);
    const width=Math.max(1,Math.round(rect.width*dpr));
    const height=Math.max(1,Math.round(rect.height*dpr));
    if(canvas.width!==width || canvas.height!==height){
      canvas.width=width;
      canvas.height=height;
    }
    ctx.setTransform(dpr,0,0,dpr,0,0);
    return {width:rect.width,height:rect.height};
  }

  // CL-WG-28: cursor value readout. Maps the pointer position back to
  // lat/lon (MapLibre unproject when the basemap is live, view-bbox math in
  // the Canvas fallback), then samples the SAME cell the spot inspector uses
  // (samplePointValue) so the readout can never disagree with the inspector.
  // Hidden honestly when the pointer is outside the data bbox or the cell has
  // no value. Touch: dragging a finger over the map shows the readout too.
  function wireCursorReadout(){
    const host=$('weather-basemap');
    if(!host || host.dataset.cursorReadoutWired==='1') return;
    host.dataset.cursorReadoutWired='1';
    host.addEventListener('pointermove',updateCursorReadout);
    host.addEventListener('pointerdown',updateCursorReadout);
    host.addEventListener('pointerleave',hideCursorReadout);
  }
  function hideCursorReadout(){
    const el=$('cursor-readout');
    if(el) el.hidden=true;
  }
  function cursorLatLon(clientX,clientY){
    const host=$('weather-basemap');
    const rect=host.getBoundingClientRect();
    const px=clientX-rect.left, py=clientY-rect.top;
    if(state.mapReady && state.map){
      const ll=state.map.unproject([px,py]);
      return {lon:ll.lng,lat:ll.lat,px,py,rect};
    }
    const v=state.view;
    return {
      lon:v.leftlon+px/rect.width*(v.rightlon-v.leftlon),
      lat:v.toplat-py/rect.height*(v.toplat-v.bottomlat),
      px,py,rect
    };
  }
  function updateCursorReadout(ev){
    const el=$('cursor-readout');
    if(!el) return;
    if(!activeFrame(state.layer)){ el.hidden=true; return; }
    const data=activeDataset(state.layer);
    const bbox=normalizeViewBbox(data?.bbox || state.view);
    const p=cursorLatLon(ev.clientX,ev.clientY);
    if(!bbox || p.lon<bbox.leftlon || p.lon>bbox.rightlon || p.lat<bbox.bottomlat || p.lat>bbox.toplat){
      el.hidden=true;
      return;
    }
    const value=samplePointValue({lon:p.lon,lat:p.lat},state.layer);
    if(!Number.isFinite(value)){
      el.hidden=true;
      return;
    }
    const cfg=layerConfig[state.layer];
    el.textContent=`${cfg?cfg.label:state.layer}：${formatValue(value,state.layer)}${wmT('（游標查值）')}`;
    el.style.left=`${Math.max(4,Math.min(p.px+12,p.rect.width-el.offsetWidth-4))}px`;
    el.style.top=`${Math.max(4,p.py-34)}px`;
    el.hidden=false;
  }

  function pickSpotAtPoint(px,py){
    let best=null;
    const targets=state.spotHitTargets || [];
    for(const target of targets){
      const d=Math.hypot(target.x-px,target.y-py);
      if(!best || d<best.d) best={target,d};
    }
    if(!best || best.d>Math.max(24,(best.target.radius || 0)+10)) return;
    const spots=best.target.spots || [];
    if(spots.length>1){
      zoomToSpotCluster(spots);
      return;
    }
    const spot=spots[0];
    if(spot){
      $('spot-select').value=spot.spot_id;
      selectSpot(spot.spot_id);
      // CL-UI-92: map-marker click opens the mockup mini card at the marker.
      wmOpenMini(spot.spot_id);
    }
  }

  // CL-CI-39: MapLibre needs a WebGL context. Headless CI Chromium (and any
  // device with WebGL disabled) returns null from getContext('webgl'), and the
  // old code constructed the map unconditionally: the exception left
  // #weather-basemap at 0 height, so the zoom/reset controls never laid out and
  // the page silently lost its whole map area. Probe once and render an honest
  // fallback panel instead of a zero-height hole.
  function webglAvailable(){
    try{
      const c=document.createElement('canvas');
      return !!(c.getContext('webgl2')||c.getContext('webgl')||c.getContext('experimental-webgl'));
    }catch(_){ return false; }
  }
  function showWebglFallback(){
    // CL-UI-126: the canvas fallback draws from state.view — land it on the
    // same per-region opening camera the MapLibre path uses (deep links keep
    // their own camera; applyRegionDefaultCamera is a no-op for those).
    applyRegionDefaultCamera();
    const wrap=document.querySelector('.map-wrap');
    if(!wrap||wrap.dataset.webgl==='unsupported')return;
    wrap.dataset.webgl='unsupported';
    const host=document.getElementById('weather-basemap');
    if(host){
      const box=document.createElement('div');
      box.className='wm-webgl-fallback';
      box.setAttribute('role','status');
      box.textContent=wmT('此環境不支援 WebGL，地圖無法顯示；請改用支援 WebGL 的瀏覽器。');
      host.appendChild(box);
    }
    const status=document.getElementById('basemap-status');
    if(status)status.hidden=true;
    const reset=document.getElementById('reset-view');
    if(reset)reset.hidden=true;
    const locate=document.getElementById('locate-spot');
    if(locate)locate.hidden=true;
    console.warn('[weather-map] WebGL unavailable; rendering the explicit fallback panel');
  }
  async function initBasemap(){
    setBasemapStatus('loading',wmT('底圖載入中…'));
    if(!webglAvailable()){ showWebglFallback(); return; }
    try{
      const maplibregl=await import(MAPLIBRE_MODULE);
      // CL-UI-105（owner）：初始相機必須落在地區 bbox。PNG stub / 異常資料缺
      // bbox 時 normalizeViewBbox 會回 null，建構子 center 變 NaN → MapLibre
      // 落回預設 [0,0]（幾內亞/肯亞一帶）——加上 state.view 與地區 bbox 兩層
      // 後備，無 ?spot= 時一律以台灣（地區預設 bounds）為初始定位。
      const b=normalizeViewBbox(state.data.bbox)
        ||normalizeViewBbox(state.view)
        ||normalizeViewBbox(regionBbox());
      const map=new maplibregl.Map({
        container:'weather-basemap',
        style:CLUI114_FLAGS.light ? BASEMAP_STYLE : CLUI114_DARK_STYLE,
        center:[(b.leftlon+b.rightlon)/2,(b.bottomlat+b.toplat)/2],
        zoom:5.4,
        bearing:0,
        pitch:0,
        dragRotate:false,
        touchPitch:false,
        attributionControl:false
      });
      state.map=map;
      // CL-CDP-CI-1: one place to read the opening-camera truth from CI.
      window.__weatherGridCameraDiag=()=>{
        try{
          const box=map.getContainer?map.getContainer().getBoundingClientRect():null;
          const c=(state.mapReady&&map.getCenter)?map.getCenter():null;
          return {mapReady:!!state.mapReady, fallback:!(state.mapReady&&state.map),
            region:state.region, deepLinkSpot:(state.deepLink&&state.deepLink.spot)||null,
            zoom:(state.mapReady&&map.getZoom)?map.getZoom():null,
            center:c?{lat:c.lat,lng:c.lng}:null,
            container:box?{w:Math.round(box.width),h:Math.round(box.height)}:null,
            lastSettle:state.__camSettle||null};
        }catch(e){return {error:String(e)};}
      };
      // CL-WG-09: 頁面初次載入的相機狀態＝fitBounds(地區 bbox, 適當 padding)
      // ——縮到最小、完整資料範圍入鏡。建構子原本的固定 zoom 5.4 只是
      // MapLibre 初始化的暫態；在建好 map 後立刻以 fitBounds 覆蓋
      // （MapLibre fitBounds 依容器長寬比自動決定縮放，寬/窄螢幕皆然，
      // 不自行計算 zoom 數值）。本頁不啟用 MapLibre Hash 外掛、也不讀寫
      // URL hash，故無殘留 hash 狀態需要覆蓋；相機一律從全景開始。
      setViewBbox(state.view || state.data.bbox);
      applyCameraLimits();
      map.touchZoomRotate.disableRotation();
      map.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-right');
      map.addControl(new maplibregl.AttributionControl({compact:true}),'bottom-right');

      const timeout=window.setTimeout(()=>{
        if(state.mapReady) return;
        try{ map.remove(); }catch(_){}
        state.map=null;
        canvas.style.pointerEvents='auto';
        setBasemapStatus('fallback',wmT('圖資載入失敗 · Canvas fallback'));
        renderAll();
      },4000);   // CL-UI-109 (P2-3): 8s → 4s，慢網更快落入誠實 fallback

      map.on('load',()=>{
        try{ window.__weatherGridMap=map; }catch(_){}
        window.clearTimeout(timeout);
        state.mapReady=true;
        canvas.style.pointerEvents='none';
        setBasemapStatus('ready','MapLibre · OpenFreeMap');
        setViewBbox(state.view || state.data.bbox);
        clampSpotCameraZoom();
        // CL-CDP-CI-1: a fitBounds that ran while the container still had a
        // placeholder size settles near East Asia (measured zoom 6.575 in CI,
        // ≥7 expected). Once the map has actually loaded, re-fit the region
        // default if the camera is still zoomed out and the URL carries no
        // explicit camera — user cameras are never overridden.
        try{
          const hasSpot=!!(state.deepLink&&state.deepLink.spot);
          const settle=()=>{
            if(hasSpot || urlHasExplicitCamera()) return;
            if(!state.map || !state.map.getContainer()) return;
            const box=state.map.getContainer().getBoundingClientRect();
            if(box.width<50 || box.height<50) return;
            if(map.getZoom() < 7) applyRegionDefaultCamera({force:true});
          };
          settle();
          // the container can still be settling one frame later
          window.setTimeout(settle, 350);
        }catch(_){ /* camera settle is best-effort */ }
        // CL-WG-24: preserve the camera that setViewBbox just fitted. A
        // deep-link spot camera can land on state.view BEFORE the basemap
        // 'load' event fires (deferred full-bundle spot application while
        // MapLibre is still initializing); the plain applyCameraLimits()
        // here re-fit the region bbox and clobbered that spot view, so the
        // deep link landed on the region fit with the spot marker only.
        // preserveCamera keeps the just-fitted state.view camera while the
        // limits (maxBounds/minZoom) still derive from the region fit, so
        // CL-WG-06/07/10 region confinement is unchanged.
        applyCameraLimits({preserveCamera:true});
        // CL-UI-126: a plain region entry (no ?focus= / ?spot=) now lands on
        // the region's own opening camera instead of the whole regional bbox.
        applyRegionDefaultCamera();
        // CL-UI-123: the sidebar can be shown/hidden without a viewport
        // resize; watch it so the fit padding (and therefore the camera)
        // follows the live layout.
        observeSpotPanelLayout();
        hideBoundaryLineLayers(map);
        hideBasemapLabelNoise(map);
        clui114ApplyBasemapAB(map);   // CL-UI-117: 方案 C 預設（?wgBasemapLight=1 逃生口）
        renderAll();
      });
      // CL-UI-107: re-apply after ANY style mutation (late tile-metadata
      // updates, style reloads). hideBoundaryLineLayers is idempotent, so
      // this cannot loop.
      map.on('styledata',()=>{ hideBoundaryLineLayers(map); clui114ApplyBasemapAB(map); });
      map.on('move',()=>{
        if(!state.mapReady) return;
        // CL-WG-24: live camera hook for headless verification (same spirit
        // as __weatherGridCoverageDebug / __weatherGridDeepLink).
        try{ window.__weatherGridCamera={center:map.getCenter(),zoom:map.getZoom()}; }catch(_){}
        draw();
      });
      map.on('resize',()=>{
        syncCanvasSize();
        // CL-WG-10: resize 時使用者相機仍在新地區範圍內，保留原視角。
        applyCameraLimits({preserveCamera:true});
        // CL-UI-123: the fit padding is measured from the live layout (side
        // panel width, timeline band), so a rotation/resize must re-run the
        // region camera fit — otherwise a portrait phone re-clips the box.
        // Only while the camera is still on the region's home view.
        syncRegionViewForLayout();
        draw();
      });
      map.on('click',ev=>pickSpotAtPoint(ev.point.x,ev.point.y));
      // CL-WG-28: cursor value readout — the PRIMARY value-query channel
      // (the legend is an aid). Wires the pointermove/pointerleave handlers
      // on the basemap container; see updateCursorReadout below.
      wireCursorReadout();
      map.on('error',ev=>console.warn('WeatherGrid basemap error',ev?.error || ev));
    }catch(err){
      console.warn('WeatherGrid basemap unavailable; using Canvas fallback',err);
      state.map=null;
      state.mapReady=false;
      canvas.style.pointerEvents='auto';
      setBasemapStatus('fallback',wmT('底圖離線 · Canvas fallback'));
      renderAll();
    }
  }

  function escapeHtml(v){
    return String(v ?? '').replace(/[&<>"']/g, c => (
      {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]
    ));
  }

  async function fetchJson(url){
    const r = await fetch(url, {cache:'no-store'});
    if(!r.ok) throw new Error(`${r.status} ${url}`);
    return r.json();
  }

  // Content-addressed cache layer. The publish pipelines hash every
  // weathergrid bundle into weathergrid/index.json; a bundle whose bytes
  // never change is fetched through an immutable ?v=<sha12> URL and stored
  // in the Cache API, so repeat visits skip the download entirely. A new
  // publish produces new hashes, hence new URLs, so a cached entry can
  // never outlive the data it represents. Anything missing from the index
  // (or a storage failure) falls back to the original no-store fetch.
  const WG_CACHE = 'weathergrid-v1';
  const WG_CACHE_MAX = 40;

  async function cacheGet(url){
    if(typeof caches === 'undefined') return null;
    try{
      const store = await caches.open(WG_CACHE);
      return (await store.match(url)) || null;
    }catch(_){ return null; }
  }

  async function cachePut(url, body){
    if(typeof caches === 'undefined') return;
    try{
      const store = await caches.open(WG_CACHE);
      const keys = await store.keys();
      if(keys.length >= WG_CACHE_MAX){
        // Evict oldest-first beyond the cap so the store stays bounded.
        for(const key of keys.slice(0, keys.length - WG_CACHE_MAX + 1)){
          await store.delete(key);
        }
      }
      await store.put(url, new Response(body, {
        headers:{'Content-Type':'application/json'}
      }));
    }catch(_){ /* storage unavailable: caching is best-effort */ }
  }

  async function fetchVersioned(path){
    const index = state.wgIndex;
    const entry = index && index.files ? index.files[path] : null;
    if(!entry) return fetchJson(clUrl(`./weathergrid/${path}`));
    const version = entry.sha256.slice(0, 12);
    const url = clUrl(`./weathergrid/${path}?v=${version}`);
    const cached = await cacheGet(url);
    if(cached){
      const body = await cached.text();
      return JSON.parse(body);
    }
    let body;
    try{
      const r = await fetch(url, {cache:'no-store'});
      if(!r.ok) throw new Error(`${r.status} ${url}`);
      body = await r.text();
    }catch(err){
      // Versioned URL failed (e.g. CDN miss right after a publish):
      // fall back to the canonical path rather than failing the layer.
      console.warn(`versioned fetch failed for ${path}; retrying canonical`, err);
      return fetchJson(clUrl(`./weathergrid/${path}`));
    }
    await cachePut(url, body);
    return JSON.parse(body);
  }

  async function loadWeatherGridIndex(){
      try{
        state.wgIndex = await fetchJson(clUrl('./weathergrid/index.json'));
      }catch(_){
        state.wgIndex = null;
      }
      return state.wgIndex;
    }

    // ===== CL-WG-16: pre-rendered PNG frame path =====
    // CI publishes per-layer/per-frame PNGs rasterised by
    // scripts/weathergrid_png_prerender.mjs from the same palette module the
    // browser draws with. When the manifest covers the active source+layer+
    // frame and its palette_version matches, the map pastes the frame image
    // instead of rasterising the JSON grid — the JSON bundle then loads in the
    // background for interactive features (cursor readout, uncovered layers).
    // Any mismatch (missing manifest, palette drift, uncovered layer/frame)
    // falls back to the original JSON rendering.

    async function loadPngManifest(regionId){
      // A/B escape hatch for measurement and incident triage.
      try{
        if(new URLSearchParams(window.location.search).has('nopng')) return null;
        const r = await fetch(clUrl(`./weathergrid/png/${regionId}/manifest.json`), {cache:'no-store'});
        if(!r.ok) return null;
        const m = await r.json();
        return (m && m.schema_version===1) ? m : null;
      }catch(_){ return null; }
    }

    function pngManifestUsable(manifest){
      return Boolean(
        manifest &&
        manifest.palette_version === PNG_PALETTE_VERSION &&
        manifest.sources
      );
    }

    // Which region source does this dataset belong to (identity match on the
    // state field the catalog assigns bundles to)?
    function pngSourceIdFor(dataset){
      if(!dataset) return null;
      for(const entry of regionManifest(state.region)){
        if(state[entry.field] === dataset) return entry.id;
      }
      return null;
    }

    // Pure decision helper (unit-tested): should this dataset/layer/frame draw
    // from a pre-rendered PNG, and which file?
    function pngFrameDecision(dataset, layer, frameInfo, manifest){
      if(!pngManifestUsable(manifest)) return {ok:false, reason:'manifest_unavailable_or_version'};
      if(!frameInfo?.valid_time_utc) return {ok:false, reason:'no_frame'};
      const sourceId = pngSourceIdFor(dataset);
      if(!sourceId) return {ok:false, reason:'source_unknown'};
      const src = manifest.sources[sourceId];
      if(!src) return {ok:false, reason:'source_not_prerendered'};
      const layerEntry = src.layers?.[layer];
      if(!layerEntry?.covered) return {ok:false, reason:'layer_not_covered'};
      const frame = layerEntry.frames?.find(f => f.valid_time_utc === frameInfo.valid_time_utc);
      if(!frame) return {ok:false, reason:'frame_not_covered'};
      return {ok:true, sourceId, src, layerEntry, frame};
    }

    function pngImageEntry(file){
      let entry = state.pngImages.get(file);
      if(entry) return entry;
      const img = new Image();
      entry = {img, ready:false};
      img.onload = () => {
        entry.ready = true;
        // A frame that arrives after a draw attempt must still appear.
        renderAll();
      };
      img.onerror = () => { entry.failed = true; };
      img.src = clUrl(`./weathergrid/png/${state.region}/${file}`);
      state.pngImages.set(file, entry);
      return entry;
    }

    function pngPrefetchNeighbors(decision){
      if(!decision.ok) return;
      const frames = decision.layerEntry.frames || [];
      const idx = frames.findIndex(f => f.valid_time_utc === decision.frame.valid_time_utc);
      const next = frames[idx + 1];
      if(next && !state.pngImages.has(next.file)) pngImageEntry(next.file);
    }

    // Returns true when the active frame was (or is being) drawn from a PNG.
    // Only returns true once the image is actually decoded, so the caller can
    // fall back to JSON rendering until then.
    function drawPngFrame(data,cfg,visibleView){
      const decision = pngFrameDecision(data, state.layer, frame(), state.pngManifest);
      if(!decision.ok) return false;
      const entry = pngImageEntry(decision.frame.file);
      if(!entry.ready) return false;
      const src = decision.src;
      const b = normalizeViewBbox(src.bbox);
      if(!b) return false;
      const rows = src.grid?.rows, cols = src.grid?.cols;
      if(!rows || !cols) return false;
      const lats = src.grid.latitudes, lons = src.grid.longitudes;
      const latStep = rows>1 ? Math.abs(lats[1]-lats[0]) : .25;
      const lonStep = cols>1 ? Math.abs(lons[1]-lons[0]) : .25;
      const centerLon = state.map && state.mapReady
        ? state.map.getCenter().lng
        : (state.view.leftlon+state.view.rightlon)/2;
      const norm = lon => {
        let v = Number(lon);
        while(v-centerLon>180) v-=360;
        while(v-centerLon<-180) v+=360;
        return v;
      };
      const west=norm(b.leftlon)-lonStep/2;
      const east=norm(b.rightlon)+lonStep/2;
      const north=b.toplat+latStep/2;
      const south=b.bottomlat-latStep/2;
      const nw=project(west,north);
      const se=project(east,south);
          const x=Math.min(nw.x,se.x);
          const y=Math.min(nw.y,se.y);
          const w=Math.abs(se.x-nw.x);
          const h=Math.abs(se.y-nw.y);
      if(!Number.isFinite(w)||!Number.isFinite(h)||w<4||h<4) return false;
      pngPrefetchNeighbors(decision);
      ctx.save();
      // Per-cell alpha is baked into the PNG; the user slider and the cloud
      // overlay cap apply here (same product as the smooth-field path bakes).
      ctx.globalAlpha=Math.max(0,Math.min(1,(state.weatherOpacity===undefined?1:state.weatherOpacity)*layerOpacityCap(cfg)));
      ctx.imageSmoothingEnabled=true;
      ctx.imageSmoothingQuality='high';
      ctx.drawImage(entry.img,x,y,w,h);
      ctx.restore();
      // CL-WG-16 telemetry (debug-only globals, mirrors __weatherGridPreviewReady):
      if(!window.__weatherGridPngFirstDraw) window.__weatherGridPngFirstDraw = performance.now();
      window.__weatherGridPngDrawCount = (window.__weatherGridPngDrawCount||0)+1;
      return true;
    }

    // Lightweight dataset built from the PNG manifest so the first paint can
    // render before the heavy JSON bundle arrives. Declares only the covered
    // layers; frame values are empty (the PNG carries the pixels) and the real
    // bundle replaces this object when it lands.
    function stubDatasetFromManifest(manifest, sourceId){
      const src = manifest.sources[sourceId];
      if(!src) return null;
      const covered = Object.entries(src.layers||{}).filter(([,l])=>l.covered);
      if(!covered.length) return null;
      const fields = {};
      for(const [key, layerEntry] of covered){
        const meta={scale:Number.isFinite(layerEntry.scale)?layerEntry.scale:1};
        if(Number.isFinite(layerEntry.wrap)) meta.wrap=layerEntry.wrap;
        fields[key]=meta;
      }
      const frames = (covered[0][1].frames||[]).map(f=>({
        forecast_hour:f.forecast_hour,
        valid_time_utc:f.valid_time_utc,
        values:{}
      }));
      if(!frames.length) return null;
      return {
      model: src.model || sourceId,
      source_kind: src.source_kind || 'forecast',
      png_prerendered: true,
      bbox: src.bbox,
      grid: src.grid,
      cycle: src.cycle || null,
      spots: [],
      fields,
      frames
    };
    }

  // Packed bundle hydration. Publishes mark themselves with
  // bundle_encoding "i16gz-v1": every quantized field array travels as
  // base64(gzip(int16 LE)) and hydrates back to the plain integer/missing
  // arrays the rest of the pipeline already understands. decodeValue then
  // applies the same field scale as before, so no downstream code changes.
  const PACKED_NULL_SENTINEL = -32768;

  async function decodePackedInt16Gz(entry){
    if(typeof DecompressionStream === 'undefined'){
      throw new Error('DecompressionStream unavailable for packed bundle');
    }
    const binary = atob(entry.data);
    const bytes = new Uint8Array(binary.length);
    for(let i=0;i<binary.length;i++) bytes[i] = binary.charCodeAt(i);
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
    const buffer = await new Response(stream).arrayBuffer();
    const ints = new Int16Array(buffer);
    const out = new Array(ints.length);
    for(let i=0;i<ints.length;i++){
      out[i] = ints[i] === PACKED_NULL_SENTINEL ? null : ints[i];
    }
    return out;
  }

  async function hydratePackedBundle(bundle){
    if(!bundle || bundle.bundle_encoding !== 'i16gz-v1') return bundle;
    for(const frame of (bundle.frames || [])){
      const values = frame.values || {};
      const hydrated = {};
      for(const key of Object.keys(values)){
        const entry = values[key];
        hydrated[key] = (entry && entry.enc === 'i16gz')
          ? await decodePackedInt16Gz(entry)
          : entry;
      }
      frame.values = hydrated;
    }
    return bundle;
  }

  function normalizeHimawariBundle(raw){
    if(!raw?.grid || !raw?.fields || !raw?.values || !raw?.observation){
      throw new Error('Invalid Himawari-9 observation bundle');
    }
    const validTime=raw.observation.time_coverage_end || raw.observation.slot_utc;
    if(!validTime) throw new Error('Himawari-9 observation time missing');
    return {
      ...raw,
      model:'HIMAWARI9_AHI_OBS',
      fields:{
        ...raw.fields,
        observed_cloud_mask:{
          ...raw.fields.observed_cloud_mask,
          scale:Number.isFinite(raw.fields.observed_cloud_mask?.scale)
            ? raw.fields.observed_cloud_mask.scale
            : 1
        }
      },
      frames:[{
        forecast_hour:0,
        valid_time_utc:validTime,
        observation_time_utc:validTime,
        values:raw.values
      }]
    };
  }

  function isObservationMode(){
    return state.modelMode==='himawari' && Boolean(state.himawariData);
  }

  function isStaticEnvironmentMode(){
    return state.modelMode==='viirs' && Boolean(state.viirsData);
  }

  function observationAgeMinutes(data=state.himawariData){
    const stamp=data?.observation?.time_coverage_end || data?.observation?.slot_utc;
    const time=Date.parse(stamp || '');
    if(!Number.isFinite(time)) return null;
    return Math.max(0,(Date.now()-time)/60000);
  }

  // Progressive load contract: the GFS baseline bundle blocks first paint,
  // then every richer model arrives in the background and upgrades the auto
  // selection as it lands (renderAll after each arrival). Each bundle keeps
  // its own fail-soft try/catch, so a partial load degrades exactly like the
  // old all-at-once path — just without making the user wait ~12 MB for a
  // map they could already see.
  function unloadAllSources(){
    state.data = null;
    state.qc = null;
    state.iconData = null;
    state.iconQc = null;
    state.cwaData = null;
    state.cwaQc = null;
    state.jmaData = null;
    state.jmaQc = null;
    state.himawariData = null;
    state.himawariQc = null;
    state.camsData = null;
    state.camsQc = null;
    state.viirsData = null;
    state.viirsQc = null;
  }

  function emptyRegionDataset(regionId){
    const bbox = window.WeatherMapRegions.REGION_BBOXES[regionId];
    return {schema_version:1, provider:'none', model:'unavailable',
      bbox:{...bbox}, grid:{longitudes:[], latitudes:[], cols:0, rows:0},
      fields:{}, frames:[], spots:[]};
  }

  async function loadSourceBundle(entry, regionId){
    const dataPath = entry.file(regionId);
    const data = await hydratePackedBundle(await fetchVersioned(dataPath));
    let qc = null;
    try{ qc = await fetchVersioned(entry.qcFile(regionId)); }catch(_){ qc = null; }
    if(entry.id === 'himawari'){
      const normalized = normalizeHimawariBundle(data);
      return {data: normalized, qc};
    }
    if(entry.id === 'viirs'){
      const qcFlags = Array.isArray(qc?.flags) ? qc.flags : ['qc_missing'];
      const viirsData = data;
      const validContract = viirsData?.source==='nasa_gibs_viirs_noaa20_dnb' &&
        Boolean(viirsData?.fields?.nighttime_lights_radiance_nw_cm2_sr) &&
        qcFlags.length===0;
      if(!validContract) throw new Error('VIIRS nighttime-light artifact failed contract/QC gate');
    }
    return {data, qc};
  }

  function assignSourceBundle(entry, bundle){
    if(!bundle) return;
    state[entry.field] = bundle.data;
    const qcField = entry.field === 'data' ? 'qc' : entry.field.replace(/Data$/, 'Qc');
    state[qcField] = bundle.qc;
  }

  function regionStatusText(status){
    if(status==='unavailable') return wmT('此地區尚無已發布資料源');
    if(status==='loading') return wmT('資料載入中…');
    if(status==='demo') return wmT('DEMO 範例資料');
    return wmT('已載入');
  }

  async function loadEnhancementsSequentially(){
    const regionId = state.region;
    const manifest = regionManifest(regionId);
    for(const entry of manifest){
      if(entry.id === REGION_BASELINE_SOURCE) continue;
      try{
        const bundle = await loadSourceBundle(entry, regionId);
        // Region may have switched while bundles were in flight.
        if(state.region !== regionId) return;
        assignSourceBundle(entry, bundle);
        refreshModelControls();
        renderAll();
      }catch(err){
        console.warn(`WeatherGrid ${entry.id} bundle unavailable for ${regionId}`, err);
      }
    }

    try{
      const coveragePath = regionId === 'tw'
        ? 'weathergrid_coverage_browser.json'
        : `weathergrid_coverage_${regionId}_browser.json`;
      state.coverage = await fetchVersioned(coveragePath);
      state.coverageSource = 'live';
    }catch(err){
      console.warn(`Live subject-aware coverage bundle unavailable for ${regionId}`, err);
      state.coverage = {schema_version:1,spots:[]};
      state.coverageSource = regionId === 'tw' ? 'missing' : 'unpublished';
    }
    if(state.region !== regionId) return;
    refreshModelControls();
    renderAll();
  }

  async function activateRegion(regionId, {initial=false}={}){
    state.region = regionId;
    applyRegionAspect(regionId);
    stopTimelinePlayback();
    unloadAllSources();
    state.pngManifest = null;
    state.pngImages = new Map();
    state.modelMode = 'auto';
    state.layer = 'low_cloud_percent';
    state.spotId = '';
    state.opportunityId = '';
    state.frameIndex = 0;
    state.frameAnchorTouched = false;
    state.source = 'loading';
    state.coverage = {schema_version:1,spots:[]};
    state.coverageSource = 'loading';
    const bbox = regionBbox();
    state.view = window.WeatherMapRegions.normalizeBbox(bbox);

    const manifest = regionManifest(regionId);
    const baseline = manifest.find(entry => entry.id === REGION_BASELINE_SOURCE) || manifest[0];
    let baselineLoaded = false;
    if(baseline){
      // CL-WG-16: if the CI-published PNG manifest covers this baseline
      // source, first paint uses pre-rendered frames and the heavy JSON
      // bundle loads in the background; otherwise load the bundle directly
      // (original path).
      const pngManifest = await loadPngManifest(regionId);
      if(pngManifest) state.pngManifest = pngManifest;
      const stub = pngManifestUsable(pngManifest) && pngManifest.sources[baseline.id]
        ? stubDatasetFromManifest(pngManifest, baseline.id)
        : null;
      if(stub){
        state.data = stub;
        state.source = 'live';
        window.__wg16StubAt = performance.now();
        baselineLoaded = true;
        // The small QC artifact travels ahead of the bundle so honest QC
        // labels never wait for the full forecast payload.
        try{ state.qc = await fetchVersioned(baseline.qcFile(regionId)); }
        catch(qcErr){ console.warn('WeatherGrid baseline QC unavailable', qcErr); state.qc = null; }
        // Full bundle lands in the background and replaces the stub.
        (async () => {
          try{
            const bundle = await loadSourceBundle(baseline, regionId);
            if(state.region !== regionId) return;
            assignSourceBundle(baseline, bundle);
            window.__weatherGridBaselineBundleReadyAt = performance.now();
            // CL-WG-32: the PNG-stub first paint carries no spots, and the
            // only refreshSpotOptions() call in activateRegion's tail ran
            // against the stub — after the full bundle replaces state.data
            // the #spot-select stayed at the placeholder forever. Rebuild
            // the option list (and the deep-link spot entry, which needs
            // the refreshed options to land on a real spot) here.
            refreshSpotOptions();
          }catch(err){
            if(state.region !== regionId || !state.data?.png_prerendered) return;
            console.warn(`WeatherGrid baseline bundle unavailable for ${regionId}`, err);
            if(initial && regionId === 'tw'){
              try{
                state.data = await fetchJson(FALLBACK_DATA);
                state.qc = null;
                state.source = 'demo';
              }catch(_){ return; }
            }else{
              state.data = emptyRegionDataset(regionId);
              state.source = 'unavailable';
            }
          }
          refreshModelControls();
          renderAll();
          // CL-WG-19: the deferred spot deep-link part lands with the full
          // bundle (the PNG-stub first paint carries no spots).
          applyDeepLinkSpotEntry();
          // CL-UI-105（owner）：?spot= 跨頁帶回只帶回合法值——bundle 到齊後
          // 仍解析不到該 id（形狀合法但不存在）時，把 spot 參數從 URL 撤下，
          // 相機維持地區預設 bounds（fail-closed，不拋錯）。
          {
            const dlAfterBundle=state.deepLink;
            if(dlAfterBundle && dlAfterBundle.spot && !state.deepLinkSpotApplied){
              dlAfterBundle.spot=null;
              dlAfterBundle.urlKeys=(dlAfterBundle.urlKeys||[]).filter(k=>k!=='spot');
              syncDeepLinkUrl(state.region,{keepEntryKeys:true});
            }
          }
          // Enhancement bundles are loaded by activateRegion's normal tail
          // (source==='live' && baselineLoaded), so nothing extra here.
        })();
      }else{
        try{
          const bundle = await loadSourceBundle(baseline, regionId);
          assignSourceBundle(baseline, bundle);
          state.source = 'live';
          window.__weatherGridBaselineBundleReadyAt = performance.now();
          baselineLoaded = true;
        }catch(err){
          console.warn(`WeatherGrid baseline bundle unavailable for ${regionId}`, err);
        }
      }
    }
    if(!baselineLoaded){
      if(initial && regionId === 'tw'){
        state.data = await fetchJson(FALLBACK_DATA);
        state.qc = null;
        state.source = 'demo';
      }else{
        // Honest empty region: no published source covers this bbox yet.
        state.data = emptyRegionDataset(regionId);
        state.source = 'unavailable';
      }
    }

    // CL-WG-06: fit the camera to the region's data bbox (the region bbox is
    // the owner-scoped display extent; the source bundle bbox can be wider
    // and would show sea/other land outside the data range).
    setViewBbox(bbox);
    applyCameraLimits();
    // CL-UI-123: a region switch lands on that region's opening camera too
    // (tw = the derived island fit), so ?region=tw and the region dropdown
    // cannot disagree. No-op when the URL or a selected spot owns the camera.
    applyRegionDefaultCamera();
    if(initial){
      initControls();
      initBasemap();
      window.__weatherGridPreviewReady = true;
    }
    refreshModelControls();
    renderRegionCards();
    refreshSpotOptions();
    if(initial){
      // CL-WG-19: region-context memory + URL sync on the entry load. The
      // region param (if any) is authoritative and the URL keys that came
      // with the deep link are preserved; the memory records the region
      // that actually loaded for the next param-less visit.
      persistRegion(state.region);
      syncDeepLinkUrl(state.region, {keepEntryKeys:true});
      applyDeepLinkEntry();
    }
    if(state.source === 'live' && baselineLoaded){
      renderAll();
      loadEnhancementsSequentially();
    }else{
      renderAll();
    }
  }

  async function switchRegion(regionId){
    if(!window.WeatherMapRegions.REGION_BBOXES[regionId]) return;
    if(regionId === state.region) return;
    await activateRegion(regionId);
    // CL-WG-19: region-context memory + URL sync on every region switch.
    persistRegion(regionId);
    syncDeepLinkUrl(regionId);
  }

  function renderRegionCards(){
    const host = $('region-switch');
    if(!host) return;
    const labels = window.WeatherMapRegions.REGION_LABELS;
    const meta = window.WeatherMapRegions.REGION_CARD_META;
    // CL-I18N-12B: the card title (and the mobile region <select>) printed the
    // zh-TW name in every language; the dictionary already carries en/ja.
    const nameFor = (label) => label[WM_LANG] || label['zh-TW'];
    const subFor = (label) => ['en','ja'].filter(l=>l!==WM_LANG).map(l=>label[l]).filter(Boolean).join(' · ');
    host.innerHTML = window.WeatherMapRegions.REGION_ORDER.map(id => {
      const active = id === state.region;
      const label = labels[id];
      const title = nameFor(label);
      const subtitle = subFor(label);
      return `<button type="button" class="region-card${active ? ' active' : ''}" ` +
        `data-region="${id}" aria-pressed="${active}" ` +
        `title="${escapeHtml(subtitle)}">` +
        `<span class="region-card-flag">${meta[id].flag}</span>` +
        `<span class="region-card-name">${escapeHtml(title)}</span>` +
        `<span class="region-card-sub">${escapeHtml(subtitle)}</span>` +
        `</button>`;
    }).join('');
    for(const card of host.querySelectorAll('button[data-region]')){
      card.addEventListener('click', () => switchRegion(card.dataset.region));
    }
    // CL-UI-105（owner）：行動版地區下拉與卡片列同一資料源（label 字典），
    // 每次重渲同步 selected 值；桌面 select 隱藏、值同步無副作用。
    const regionSelect=$('region-select');
    if(regionSelect){
      regionSelect.innerHTML = window.WeatherMapRegions.REGION_ORDER.map(id =>
        `<option value="${id}"${id===state.region?' selected':''}>`+
        `${escapeHtml(nameFor(labels[id]))}</option>`).join('');
      regionSelect.value=state.region;
    }
  }

  // ===== CL-WG-19: deep-link entry state =====
  // URL 參數驅動初始狀態（卡片頁深連結）。解析在純模組
  // assets/weather-map-deeplink.js；任何非法參數 fail-closed 退預設，
  // 不報錯。URL 同步一律 history.replaceState，不污染瀏覽歷史。

  function readDeepLinkParams(){
    try{
      const sp = new URLSearchParams(window.location.search);
      return window.WeatherMapDeepLink.parseDeepLinkParams(sp, {
        validRegions: window.WeatherMapRegions.REGION_ORDER,
        maxZoom: window.WeatherMapRegions.CAMERA_MAX_ZOOM
      });
    }catch(_){
      return window.WeatherMapDeepLink.parseDeepLinkParams(null, {});
    }
  }

  function readStoredRegion(){
    try{
      const v = window.localStorage.getItem(window.WeatherMapDeepLink.REGION_MEMORY_KEY);
      return typeof v === 'string' ? v : null;
    }catch(_){ return null; }
  }

  function persistRegion(regionId){
    try{
      window.localStorage.setItem(window.WeatherMapDeepLink.REGION_MEMORY_KEY, regionId);
    }catch(_){ /* storage unavailable: memory is best-effort */ }
    // CL-UI-28: cross-page region carry back to the cards page — the nav
    // 卡片 item carries ?region= so the cards page locates its dropdown to
    // the region being viewed here (blueprint §7.2; card page fail-closes
    // to its own tw/jp/us set on unknown regions).
    try{
      document.querySelectorAll('.site-nav a[data-nav-target="cards"]').forEach(a=>{
        a.href='./index.html?region='+encodeURIComponent(regionId);
      });
    }catch(_){ /* nav absent: carry is best-effort */ }
  }

  // URL sync: replaceState only. On a user region switch the stale
  // spot/layer/subject/focus params are dropped; on the deep-link entry load
  // the original URL keys are preserved while the URL region still wins.
  function syncDeepLinkUrl(regionId, {keepEntryKeys=false}={}){
    try{
      const url = new URL(window.location.href);
      url.searchParams.set('region', regionId);
      // Keep only the entry keys whose parameter actually parsed to a valid
      // value (fail-closed: illegal params are dropped from the URL too).
      const keep = new Set(keepEntryKeys
        ? (state.deepLink.urlKeys || []).filter(k => {
            const v = state.deepLink[k];
            return v !== null && v !== undefined && v !== '';
          })
        : []);
      for(const key of ['spot','layer','subject','focus']){
        if(!keep.has(key)) url.searchParams.delete(key);
      }
      // searchParams encodes commas; keep the focus param human-readable.
      url.search = url.search.replace(/%2C/gi, ',');
      window.history.replaceState(null, '', url);
    }catch(_){ /* URL sync is best-effort */ }
  }

  // &focus=lat,lon,zoom camera: jump the MapLibre camera (clamped by the
  // region maxBounds set by applyCameraLimits); the canvas-fallback path
  // still lands on the same view because state.view mirrors the focus bbox.
  function applyDeepLinkFocusCamera(focus){
    const cam = window.WeatherMapDeepLink.focusCamera(focus, window.WeatherMapRegions.CAMERA_MAX_ZOOM);
    if(!cam) return false;
    const bbox = window.WeatherMapDeepLink.focusBboxFromCamera(cam.center[1], cam.center[0], cam.zoom);
    if(bbox) setViewBbox(bbox);
    if(state.mapReady && state.map){
      state.map.jumpTo({center:cam.center, zoom:cam.zoom});
    }
    return true;
  }

  // spot without focus: fit a spot-centered view sized from the region bbox
  // scale (module pure fn; zoom settles ~9–11 via fitBounds, CL-WG-19 #3).
  // CL-WG-24: the spot landing view must settle at photography zoom 9-11
  // regardless of viewport aspect (fitBounds alone lands below 9 on wide
  // windows). Applied both on the live-map path and again on the basemap
  // 'load' handler, because the deferred spot application can run before
  // MapLibre finishes initializing. focus param keeps its explicit zoom.
  function clampSpotCameraZoom(){
    const dl=state.deepLink;
    if(!dl || dl.focus || !state.deepLinkSpotApplied) return false;
    if(!(state.mapReady && state.map)) return false;
    const z=state.map.getZoom();
    const clamped=Math.max(9,Math.min(11,z));
    if(Math.abs(clamped-z)>1e-6){
      state.map.jumpTo({center:state.map.getCenter(),zoom:clamped});
    }
    return true;
  }

  function applyDeepLinkSpotCamera(spot){
    const bbox = window.WeatherMapDeepLink.spotFocusBbox(
      spot.lat, spot.lon, state.region, window.WeatherMapRegions.REGION_BBOXES);
    if(!bbox) return false;
    setViewBbox(bbox,{animate:true,maxZoom:11});
    clampSpotCameraZoom();
    // preserveCamera: the spot view is the current camera here; limits
    // (maxBounds/minZoom) still derive from the region fit so the region
    // confinement of CL-WG-06/07/10 is never weakened.
    applyCameraLimits({preserveCamera:true});
    return true;
  }

  // Entry application, initial load only. Priority: layer param > subject
  // mapping > region default (already set by activateRegion); focus param >
  // spot-centered camera > region fit (already done by activateRegion).
  // The spot part is deferred when the spots list is not on disk yet (the
  // PNG-stub first-paint path swaps in the full bundle in the background;
  // applyDeepLinkSpotEntry is retried on its arrival).
  function applyDeepLinkEntry(){
    const dl = state.deepLink;
    if(!dl || !dl.hasAny) return;
    const layers = availableLayerKeys();
    let wanted = null;
    if(dl.layer && layers.includes(dl.layer)){
      wanted = dl.layer;
    }else if(dl.subject){
      wanted = window.WeatherMapDeepLink.resolveSubjectLayer(dl.subject, layers);
    }
    if(wanted){
      state.layer = wanted;
      refreshModelControls();
    }
    if(dl.layer && wanted !== dl.layer){
      // Layer param invalid for this region: fail-closed to the default and
      // drop the illegal key from the synced URL as well.
      dl.layer = null;
      dl.urlKeys = (dl.urlKeys || []).filter(k => k !== 'layer');
      syncDeepLinkUrl(state.region, {keepEntryKeys:true});
    }
    // A focus param applies regardless of the spot param (focus wins over
    // the spot-centered camera when both are present).
    if(dl.focus) applyDeepLinkFocusCamera(dl.focus);
    applyDeepLinkSpotEntry();
    if(!state.deepLinkSpotApplied){
      // No spot camera pending (no spot param, unknown id, or spots not on
      // disk yet) — still publish the entry state for verification.
      // CL-UI-105（owner）：?spot= 只帶回合法值 — spots 已在盤上仍找不到該
      // id（形狀合法但不存在）＝非法參數，把 spot 從 URL 撤下；PNG-stub 首
      // 繪（spots 空）時保留，等 bundle 後到的那次重試再裁決。
      if(dl.spot && (state.data?.spots||[]).length){
        dl.spot=null;
        dl.urlKeys=(dl.urlKeys||[]).filter(k=>k!=='spot');
        syncDeepLinkUrl(state.region,{keepEntryKeys:true});
      }
      window.__weatherGridDeepLink = {
        applied:true,
        region:state.region,
        layer:state.layer,
        spotId:state.spotId,
        requested:{...dl},
        mapCenter:(state.mapReady&&state.map)?state.map.getCenter():null,
        mapZoom:(state.mapReady&&state.map)?state.map.getZoom():null,
        view:state.view ? {...state.view} : null
      };
    }
  }

  // Spot deep-link part: select the spot and set the camera (focus param
  // wins; otherwise the spot-centered adaptive view). No-op until the
  // active dataset actually carries spots.
  function applyDeepLinkSpotEntry(){
    const dl = state.deepLink;
    if(!dl || !dl.spot || state.deepLinkSpotApplied) return false;
    const spot = (state.data?.spots || []).find(s => s.spot_id === dl.spot) || null;
    if(!spot) return false;
    state.deepLinkSpotApplied = true;
    state.spotId = spot.spot_id;
    state.opportunityId = '';
    refreshSpotOptions();
    refreshOpportunityOptions();
    if(!dl.focus){
      applyDeepLinkSpotCamera(spot);
    }
    // Headless-verification hook (also used by the smoke harness): the
    // deep-link entry state after application.
    window.__weatherGridDeepLink = {
      applied:true,
      region:state.region,
      layer:state.layer,
      spotId:state.spotId,
      requested:{...dl},
      mapCenter:(state.mapReady&&state.map)?state.map.getCenter():null,
      mapZoom:(state.mapReady&&state.map)?state.map.getZoom():null,
      view:state.view ? {...state.view} : null
    };
    return true;
  }

  async function load(){
    await loadWeatherGridIndex();
    // CL-WG-19: URL region param > localStorage memory > 'tw' (owner spec).
    // The URL is authoritative whenever it carries a region param, even if
    // it differs from the last browsed region.
    state.deepLink = readDeepLinkParams();
    state.deepLinkFromUrl = Boolean(state.deepLink.region);
    const entryRegion = window.WeatherMapDeepLink.resolveInitialRegion({
      urlRegion: state.deepLink.region,
      storedRegion: readStoredRegion()
    });
    try{
      await activateRegion(entryRegion, {initial:true});
    }catch(err){
      console.warn('WeatherGrid live bundle unavailable; using demo fixture', err);
      window.__wg16LoadError = String((err && err.stack) || err);
      state.data = await fetchJson(FALLBACK_DATA);
      state.qc = null;
      state.source = 'demo';
      try{ state.coverage = await fetchJson(FALLBACK_COVERAGE); }catch(_){ state.coverage={schema_version:1,spots:[]}; }
      state.coverageSource = 'demo';
      initControls();
      initBasemap();
      window.__weatherGridPreviewReady = true;
      // CL-WG-19: demo-fallback path still applies the deep-link entry.
      applyDeepLinkEntry();
      renderAll();
    }
  }

  function modelDataset(mode=state.modelMode){
    if(mode==='himawari' && state.himawariData) return state.himawariData;
    if(mode==='jma' && state.jmaData) return state.jmaData;
    if(mode==='cwa' && state.cwaData) return state.cwaData;
    if(mode==='icon' && state.iconData) return state.iconData;
    if(mode==='cams' && state.camsData) return state.camsData;
    if(mode==='viirs' && state.viirsData) return state.viirsData;
    return state.data;
  }

  function modelQc(mode=state.modelMode){
    if(mode==='himawari' && state.himawariData) return state.himawariQc;
    if(mode==='jma' && state.jmaData) return state.jmaQc;
    if(mode==='cwa' && state.cwaData) return state.cwaQc;
    if(mode==='icon' && state.iconData) return state.iconQc;
    if(mode==='cams' && state.camsData) return state.camsQc;
    if(mode==='viirs' && state.viirsData) return state.viirsQc;
    return state.qc;
  }

  function modelLabel(mode=state.modelMode){
    if(mode==='himawari') return 'Himawari-9 2 km';
    if(mode==='jma') return 'JMA MSM 5 km';
    if(mode==='cwa') return 'CWA WRF 3 km';
    if(mode==='icon') return 'ICON Global';
    if(mode==='gfs') return 'GFS 0.25°';
    if(mode==='cams') return wmT('CAMS Global · 霧霾');
    if(mode==='viirs') return wmT('NASA GIBS · 每日夜間燈光');
    return wmT('自動');
  }

  function modelAvailable(mode){
    if(mode==='himawari') return Boolean(state.himawariData);
    if(mode==='jma') return Boolean(state.jmaData);
    if(mode==='cwa') return Boolean(state.cwaData);
    if(mode==='icon') return Boolean(state.iconData);
    if(mode==='gfs') return Boolean(state.data?.frames?.length);
    if(mode==='cams') return Boolean(state.camsData);
    if(mode==='viirs') return Boolean(state.viirsData);
    return true;
  }

  function nearestFrameIndex(data,validTime){
    if(!data?.frames?.length) return 0;
    if(!validTime) return 0;
    const target=Date.parse(validTime);
    let best=0,bestDelta=Infinity;
    data.frames.forEach((f,i)=>{
      const t=Date.parse(f.valid_time_utc);
      const d=Math.abs(t-target);
      if(Number.isFinite(d) && d<bestDelta){best=i;bestDelta=d;}
    });
    return best;
  }

  function regionFieldsBySource(){
    const map={};
    for(const entry of regionManifest(state.region)){
      const data=state[entry.field];
      if(data?.fields) map[entry.id]=data.fields;
    }
    return map;
  }

  function availableLayerKeys(){
    // CL-WG-20: wind_direction_10m_deg returns to the picker now that GFS
    // bundles carry u/v; B169 hid it while only speed+vectors existed. The
    // particle-flow switch rides on this layer's detail panel.
    const visibleLayerKeys=Object.keys(layerConfig);
    let keys;
    if(state.modelMode==='auto'){
      keys=photographerLayerOrder.filter(key=>
        visibleLayerKeys.includes(key) && Boolean(autoDataset(key)?.fields?.[key])
      );
    }else{
      const data=modelDataset();
      keys=visibleLayerKeys.filter(key=>Boolean(data?.fields?.[key]));
    }
    // Region layer mask (CL-WG-04): never offer a layer key that no enabled
    // source of this region both declares and actually carries.
    return window.WeatherMapRegions.maskLayersForRegion(
      keys,
      regionManifest(state.region),
      regionFieldsBySource()
    );
  }

  function windFieldsAvailable(){
    return Boolean(
      activeDataset('wind_speed_10m_m_s')?.fields?.wind_speed_10m_m_s &&
      activeDataset('wind_direction_10m_deg')?.fields?.wind_direction_10m_deg
    );
  }

  function isWindLayer(layer=state.layer){
    return layer==='wind_speed_10m_m_s';
  }

  // CL-WG-15: every wind-direction color field (10 m + 925/850/700 hPa) carries
  // a faint flow-arrow overlay. A meteorological angle already encodes the
  // direction, so arrows can be drawn straight from the angle field even when
  // the matching wind-speed (u/v magnitude) field is absent.
  function isWindDirectionLayer(layer=state.layer){
    return /^wind_direction_(10m|[0-9]{3}hpa)_deg$/.test(layer);
  }

  function windDirectionSpeedKey(layer=state.layer){
    const m=/^wind_direction_([0-9]{3})hpa_deg$/.exec(layer);
    return m ? `wind_speed_${m[1]}hpa_m_s` : 'wind_speed_10m_m_s';
  }

  function syncWindVectorDefault(){
    if(!state.windVectorTouched){
      state.windVectors=isWindLayer() && windFieldsAvailable();
    }
  }

  // CL-WG-08: photography-use annotations for the「目前圖層」detail panel
  // (dropdown labels stay clean single layer names).
  const PHOTOGRAPHY_LAYER_NOTES={
    low_cloud_percent:'低雲靠近山頭時常形成山霧，是拍山景與雲霧題材的主要參考。',
    high_cloud_percent:'薄高雲會把日出／日落染成霞光，作為霞光拍攝的參考。',
    shortwave_flux_w_m2:'地表短波輻射代表實際日照強度，用來判斷光線是否被雲擋住。'
  };

  function photographyLayerLabel(key){
    const labels={
      total_cloud_percent:'☁️ 全雲量',
      // CL-UI-102 (audit F6): one data column keeps ONE name — the dropdown
      // and the quick chips both read 低雲; the 山霧 wording stays in the
      // conditions note below, never as a second layer name.
      low_cloud_percent:'☁️ 低雲',
      mid_cloud_percent:'☁️ 中雲',
      high_cloud_percent:'🌤️ 高雲',
      precip_rate_mm_h:'🌧️ 即時降雨',
      visibility_km:'👁️ 能見度',
      wind_speed_10m_m_s:'💨 風場',
      aerosol_optical_depth_550nm:'🌁 霧霾 AOD',
      pm2_5_ug_m3:'🌁 PM2.5',
      relative_humidity_2m_percent:'💧 相對濕度',
      temperature_2m_c:'🌡️ 氣溫',
      precip_total_mm:'🌧️ 累積降水',
      shortwave_flux_w_m2:'☀️ 短波',
      observed_cloud_mask:'🛰️ 衛星雲遮罩',
      cloud_top_height_m:'🛰️ 雲頂高度',
      nighttime_lights_radiance_nw_cm2_sr:'🌃 夜間燈光'
    };
    return wmT(labels[key] || layerConfig[key]?.label || key);
  }

  function refreshModelControls(){
    const modelSelect=$('model-select');
    let viirsOption=modelSelect.querySelector('option[value="viirs"]');
    if(state.viirsData && !viirsOption){
      viirsOption=document.createElement('option');
      viirsOption.value='viirs';
      viirsOption.textContent=wmT('NASA GIBS · 每日夜間燈光');
      modelSelect.appendChild(viirsOption);
    }else if(!state.viirsData && viirsOption){
      viirsOption.remove();
    }
    for(const option of modelSelect.options){
      if(option.value!=='auto') option.disabled=!modelAvailable(option.value);
    }
    modelSelect.value=state.modelMode;

    const layerSelect=$('layer-select');
    const layers=availableLayerKeys();
    if(!layers.includes(state.layer) && layers.length){
      if(state.modelMode==='cwa' && layers.includes('wind_speed_10m_m_s')){
        state.layer='wind_speed_10m_m_s';
      }else{
        state.layer=layers[0];
      }
    }
    layerSelect.innerHTML=layers
      .map(key=>'<option value="'+key+'">'+photographyLayerLabel(key)+'</option>')
      .join('');
    layerSelect.value=state.layer;

    const timeline=timelineDataset();
    const slider=$('time-slider');
    slider.max=Math.max(0,(timeline?.frames?.length || 1)-1);
    state.frameIndex=Math.min(state.frameIndex,Number(slider.max));
    slider.value=state.frameIndex;
    // CL-WG-18: on open / region switch / fresh bundle arrival, default the
    // timeline to the frame nearest the current hour (absolute "now" in the
    // spot's local wall clock = UTC now; frames carry UTC valid times), not
    // the model base time that sits days in the past. A user who drags the
    // slider back has frameAnchorTouched and keeps their position.
    if(!state.frameAnchorTouched && timeline?.frames?.length>1){
      state.frameIndex=nearestFrameIndex(timeline,new Date().toISOString());
      slider.value=state.frameIndex;
    }
    slider.disabled=isObservationMode() || isStaticEnvironmentMode();

    syncWindVectorDefault();
    const hasWind=windFieldsAvailable();
    const windToggle=$('wind-vector-toggle');
    windToggle.disabled=!hasWind;
    if(!hasWind) state.windVectors=false;
    windToggle.checked=state.windVectors;
  }

  function switchModel(mode){
    const oldTime=frame()?.valid_time_utc || null;
    state.modelMode=mode;
    const timeline=timelineDataset();
    state.frameIndex=nearestFrameIndex(timeline,oldTime);
    const layers=availableLayerKeys();
    if(!layers.includes(state.layer) && layers.length){
      state.layer=(mode==='cwa' && layers.includes('wind_speed_10m_m_s'))
        ? 'wind_speed_10m_m_s'
        : layers[0];
    }
    stopTimelinePlayback();
    wmPersistSession();
    refreshModelControls();
    setViewBbox(timeline.bbox,{animate:true,maxZoom:8});
    renderAll();
  }

  function stopTimelinePlayback(){
    if(state.timelineTimer){
      window.clearInterval(state.timelineTimer);
      state.timelineTimer=null;
    }
    state.timelinePlaying=false;
  }

  function setFrameIndex(index){
    const max=Math.max(0,(timelineDataset()?.frames?.length || 1)-1);
    state.frameIndex=Math.max(0,Math.min(max,Number(index) || 0));
    // CL-WG-18: manual navigation owns the timeline from here on.
    state.frameAnchorTouched=true;
    $('time-slider').value=state.frameIndex;
    renderAll();
  }

  function toggleTimelinePlayback(){
    const count=timelineDataset()?.frames?.length || 0;
    if(count<2){
      stopTimelinePlayback();
      renderAll();
      return;
    }
    if(state.timelinePlaying){
      stopTimelinePlayback();
      renderAll();
      return;
    }
    state.timelinePlaying=true;
    // CL-WG-18: playback is manual navigation — the now-anchor must not
    // yank the timeline back on the next controls refresh.
    state.frameAnchorTouched=true;
    state.timelineTimer=window.setInterval(()=>{
      const count=timelineDataset()?.frames?.length || 0;
      if(count<2){
        stopTimelinePlayback();
        renderAll();
        return;
      }
      state.frameIndex=(state.frameIndex+1)%count;
      renderAll();
    },900);
    renderAll();
  }

  // CL-UI-106（owner）: the mobile shell drops the top info block (title +
  // model chip + cycle line). Its 模型/起報時間/解析度 facts surface here,
  // inside the ⓘ dialog — filled only on the mobile shell (1280 zero change).
  let wmDataInfoMeta=null;
  function wmRenderDataInfoMeta(){
    const host=$('data-info-meta');
    if(!host) return;
    if(!wmIsMobileShell() || !wmDataInfoMeta){ host.hidden=true; host.textContent=''; return; }
    host.hidden=false;
    host.textContent='';
    const rows=[
      [wmT('模型'),wmDataInfoMeta.model],
      [wmT('起報時間'),wmDataInfoMeta.cycle],
      [wmT('解析度'),wmDataInfoMeta.resolution]
    ];
    for(const [label,value] of rows){
      const line=document.createElement('div');
      line.className='data-info-meta-line';
      const key=document.createElement('b');
      key.textContent=label;
      line.appendChild(key);
      line.appendChild(document.createTextNode(value||'—'));
      host.appendChild(line);
    }
  }

  function initDataInfoDialog(){
    const dialog=$('data-info-dialog');
    const open=$('data-info-open');
    const close=$('data-info-close');
    if(!dialog || !open || !close) return;

    // CL-UI-108 (owner): the data-source coverage outline is opt-in ONLY.
    // The switch lives in this ⓘ dialog, defaults OFF, and re-renders the
    // data canvas immediately when toggled (the outline is canvas-drawn by
    // drawProviderBoundary on top of the active layer).
    const coverageToggle=$('data-info-coverage-toggle');
    if(coverageToggle && !coverageToggle.dataset.wired){
      coverageToggle.dataset.wired='1';
      coverageToggle.checked=Boolean(state.showCoverageOutline);
      coverageToggle.addEventListener('change',()=>{
        state.showCoverageOutline=coverageToggle.checked;
        if(state.data) renderAll();
      });
    }

    open.addEventListener('click',()=>{
      wmRenderDataInfoMeta();
      if(typeof dialog.showModal==='function') dialog.showModal();
      else dialog.setAttribute('open','');
    });
    // CL-UI-112（owner）: the mobile shell retires the top-right ⓘ row; the ⓘ
    // lives in the bottom-left legend title row now. Delegated on #legend
    // (updateLegend() re-renders the box innerHTML on every data pass).
    const legendHost=$('legend');
    if(legendHost && !legendHost.dataset.infoWired){
      legendHost.dataset.infoWired='1';
      legendHost.addEventListener('click',ev=>{
        if(!ev.target.closest || !ev.target.closest('.legend-info')) return;
        open.click();
      });
    }
    close.addEventListener('click',()=>{
      if(typeof dialog.close==='function') dialog.close();
      else dialog.removeAttribute('open');
    });
    dialog.addEventListener('click',ev=>{
      if(ev.target!==dialog) return;
      if(typeof dialog.close==='function') dialog.close();
      else dialog.removeAttribute('open');
    });
  }

  function syncInspectorVisibility(){
    const hasSpot=Boolean(state.spotId);
    $('spot-panel').hidden=!hasSpot;
    $('coverage-panel').hidden=!hasSpot;

    // On phones, do not spend an entire row on a disabled topic selector.
    // Once a Place is selected the topic selector returns beside it.
    const opportunityControl=$('opportunity-control');
    const spotControl=document.querySelector('.spot-control');
    if(opportunityControl) opportunityControl.classList.toggle('mobile-inactive',!hasSpot);
    if(spotControl) spotControl.classList.toggle('mobile-full',!hasSpot);
  }

  function initControls(){
    // CL-UI-105（owner）：行動版地區下拉——change 即切區；值由 renderRegionCards
    // 同步（桌面五大卡行為不變，此 select 桌面 display:none）。
    const regionSelect=$('region-select');
    if(regionSelect){
      regionSelect.addEventListener('change',()=>{
        if(regionSelect.value && regionSelect.value!==state.region) switchRegion(regionSelect.value);
      });
    }
    const modelSelect=$('model-select');
    modelSelect.addEventListener('change',()=>switchModel(modelSelect.value));

    const layerSelect = $('layer-select');
    const windToggle=$('wind-vector-toggle');
    const layerDetailsToggle=$('layer-details-toggle');
    const layerDetails=$('layer-details');

    if(layerDetailsToggle && layerDetails){
      layerDetailsToggle.addEventListener('click',()=>{
        const expanded=layerDetailsToggle.getAttribute('aria-expanded')==='true';
        const next=!expanded;
        layerDetailsToggle.setAttribute('aria-expanded',next?'true':'false');
        layerDetailsToggle.textContent=next?wmT('收合'):wmT('詳細');
        layerDetails.classList.toggle('is-expanded',next);
      });
    }

    const particleToggle=$('wind-particle-toggle');
    if(particleToggle){
      particleToggle.addEventListener('change',async()=>{
        if(state.windUvSidecarState==='loading') return;
        state.windParticles=particleToggle.checked;
        state.particleField=null;
        if(state.windParticles && windUvSidecarNeeded()){
          // CL-WG-22: u/v lives in an on-demand sidecar — fetch it only now,
          // with an honest disabled/loading state while it is in flight.
          particleToggle.disabled=true;
          const ok=await ensureWindUvSidecar();
          particleToggle.disabled=false;
          if(!ok){
            // Honest degradation: sidecar missing/failed -> no particle layer.
            // Never block the main map; the switch hides itself.
            state.windParticles=false;
            particleToggle.checked=false;
            state.particleField=null;
          }
        }
        syncWindParticleControl();
      });
      document.addEventListener('visibilitychange',()=>{
        if(document.hidden) stopWindParticles();
        else syncWindParticleAnimation();
      });
    }

    windToggle.addEventListener('change',()=>{
      state.windVectors=windToggle.checked;
      state.windVectorTouched=true;
      renderAll();
    });

    layerSelect.addEventListener('change', () => {
      state.layer = layerSelect.value;
      syncWindVectorDefault();
      windToggle.checked=state.windVectors;
      renderAll();
    });   // CL-UI-109 (P2-4): 換圖層不再 flash inspector（過渡期間版面狀態一致，預設收合）

    const opacitySlider=$('opacity-slider');
    opacitySlider.value=Math.round(state.weatherOpacity*100);
    opacitySlider.addEventListener('input',()=>{
      state.weatherOpacity=Number(opacitySlider.value)/100;
      renderAll();
    });

    const slider = $('time-slider');
    slider.addEventListener('input', () => {
      stopTimelinePlayback();
      setFrameIndex(Number(slider.value));
    });
    $('time-prev').addEventListener('click',()=>{
      stopTimelinePlayback();
      setFrameIndex(state.frameIndex-1);
    });
    $('time-next').addEventListener('click',()=>{
      stopTimelinePlayback();
      setFrameIndex(state.frameIndex+1);
    });
    $('time-play').addEventListener('click',toggleTimelinePlayback);

    const spotSelect = $('spot-select');
    spotSelect.addEventListener('change', () => {
      selectSpot(spotSelect.value);
    });

    // CL-UI-59: the only manual re-center path for a spot selection.
    $('locate-spot').addEventListener('click', () => {
      locateSpot();
      renderAll();
    });

    const opportunitySelect = $('opportunity-select');
    opportunitySelect.addEventListener('change', () => {
      state.opportunityId = opportunitySelect.value;
      applyCoverageView();
      renderAll();
    });

    $('reset-view').addEventListener('click', () => {
      // CL-UI-123: 「重設視角」 runs the SAME region camera routine as the
      // opening camera (tw = fitBounds over the derived island box with
      // layout-aware padding), so the button can never drift from first paint.
      // applyCameraLimits runs FIRST (duration 0) to re-confine
      // maxBounds/minZoom to the region; the region camera then animates from
      // there. Fitting after the animation started would snap it back.
      applyCameraLimits();
      applyRegionDefaultCamera({force:true,animate:true});
      renderAll();
    });

    canvas.addEventListener('click', ev => {
      if(state.mapReady) return;
      const rect=canvas.getBoundingClientRect();
      pickSpotAtPoint(ev.clientX-rect.left,ev.clientY-rect.top);
    });

    initDataInfoDialog();
    syncInspectorVisibility();
    refreshModelControls();
  }
  function refreshSpotOptions(){
    const spotSelect = $('spot-select');
    if(!spotSelect) return;
    const spots = state.data?.spots || [];
    spotSelect.innerHTML = '<option value="">'+wmT('全部景點')+'</option>' +
      spots.map(s =>
        '<option value="'+escapeHtml(s.spot_id)+'">'+escapeHtml(wmSpotName(s))+'</option>'
      ).join('');
    spotSelect.value = state.spotId || '';
    updateLocateSpotButton();
  }

  // CL-UI-59: the locate control is meaningful only when a spot is selected.
  function updateLocateSpotButton(){
    const btn = $('locate-spot');
    if(btn) btn.disabled = !state.spotId;
  }

  // CL-UI-59: selecting a spot (dropdown or canvas marker click) only swaps
  // the data panel + marker highlight. The camera (zoom + center) stays
  // wherever the user put it — re-centering happens only through the explicit
  // 「定位景點」 control (locateSpot) or the deep-link initial-load path
  // (applyDeepLinkSpotCamera).
  function selectSpot(spotId){
    state.spotId = spotId;
    state.opportunityId = '';
    refreshOpportunityOptions();
    updateLocateSpotButton();
    wmPersistSession();
    renderAll();
  }

  // CL-UI-59: manual re-center control. This is the only user path that may
  // move the camera for a spot selection (besides deep-link initial load).
  function locateSpot(){
    if(!state.spotId) return;
    const group = selectedCoverageGroup();
    const union = group && unionViewport(group.opportunities);
    if(union) fitCoverageBbox(union);
    else zoomToSpot(selectedSpot());
  }

  function refreshOpportunityOptions(){
    const select = $('opportunity-select');
    const group = selectedCoverageGroup();
    if(!state.spotId){
      select.disabled = true;
      select.innerHTML = '<option value="">'+wmT('先選景點')+'</option>';
      return;
    }
    if(!group || !group.opportunities.length){
      select.disabled = true;
      select.innerHTML = '<option value="">'+wmT('尚未建立題材 coverage')+'</option>';
      return;
    }
    select.disabled = false;
    select.innerHTML =
      '<option value="">'+wmT('全部已建 coverage 題材')+'</option>' +
      group.opportunities.map(op => {
        const suffix = op.complete ? '' : ' ⚠';
        return `<option value="${escapeHtml(op.opportunity_id)}">${escapeHtml(op.name_zh || op.opportunity_id)}${suffix}</option>`;
      }).join('');
    select.value = state.opportunityId;
  }

  function selectedSpot(){
    return (state.data?.spots || []).find(s => s.spot_id === state.spotId) || null;
  }

  function coverageGroupForSpot(spotId){
    return (state.coverage?.spots || []).find(s => s.spot_id === spotId) || null;
  }

  function selectedCoverageGroup(){
    return coverageGroupForSpot(state.spotId);
  }

  function selectedOpportunity(){
    const group = selectedCoverageGroup();
    if(!group || !state.opportunityId) return null;
    return group.opportunities.find(x => x.opportunity_id === state.opportunityId) || null;
  }

  function activeCoverageOpportunities(){
    const selected = selectedOpportunity();
    if(selected) return [selected];
    const group = selectedCoverageGroup();
    return group ? group.opportunities : [];
  }

  function zoomToSpot(spot){
    if(!spot) return;
    const lonHalf = 0.85;
    const latHalf = 0.65;
    setViewBbox({
      leftlon:spot.lon-lonHalf,
      rightlon:spot.lon+lonHalf,
      bottomlat:spot.lat-latHalf,
      toplat:spot.lat+latHalf
    },{animate:true,maxZoom:10});
  }

  function unionViewport(opportunities){
    const boxes = (opportunities || [])
      .map(x => x.viewport_bbox)
      .filter(x => x && !x.wraps_antimeridian);
    if(!boxes.length) return null;
    return {
      west:Math.min(...boxes.map(x=>x.west)),
      south:Math.min(...boxes.map(x=>x.south)),
      east:Math.max(...boxes.map(x=>x.east)),
      north:Math.max(...boxes.map(x=>x.north)),
      wraps_antimeridian:false
    };
  }

  function fitCoverageBbox(bbox){
    if(!bbox || bbox.wraps_antimeridian) return false;
    let west=Number(bbox.west), east=Number(bbox.east);
    let south=Number(bbox.south), north=Number(bbox.north);
    if(![west,east,south,north].every(Number.isFinite)) return false;
    const minLonSpan=.18, minLatSpan=.14;
    if(east-west < minLonSpan){
      const mid=(west+east)/2; west=mid-minLonSpan/2; east=mid+minLonSpan/2;
    }
    if(north-south < minLatSpan){
      const mid=(south+north)/2; south=mid-minLatSpan/2; north=mid+minLatSpan/2;
    }
    return setViewBbox(
      {leftlon:west,rightlon:east,bottomlat:south,toplat:north},
      {animate:true,maxZoom:13}
    );
  }

  function applyCoverageView(){
    const op = selectedOpportunity();
    if(op?.viewport_bbox && !op.viewport_bbox.wraps_antimeridian){
      fitCoverageBbox(op.viewport_bbox);
      return;
    }
    const group = selectedCoverageGroup();
    const union = group && unionViewport(group.opportunities);
    if(union){
      fitCoverageBbox(union);
      return;
    }
    if(selectedSpot()) zoomToSpot(selectedSpot());
  }

  function timelineDataset(){
    if(state.modelMode==='himawari' && state.himawariData) return state.himawariData;
    if(state.modelMode==='jma' && state.jmaData) return state.jmaData;
    if(state.modelMode==='cwa' && state.cwaData) return state.cwaData;
    if(state.modelMode==='icon' && state.iconData) return state.iconData;
    if(state.modelMode==='cams' && state.camsData) return state.camsData;
    if(state.modelMode==='viirs' && state.viirsData) return state.viirsData;
    return state.data;
  }

  function providerCoversBbox(bbox){
    if(!bbox || bbox.wraps_antimeridian) return false;
    const data=activeDataset(state.layer);
    const b=data?.bbox;
    if(!b) return false;
    return bbox.west >= b.leftlon && bbox.east <= b.rightlon &&
      bbox.south >= b.bottomlat && bbox.north <= b.toplat;
  }

  const cloudLayers = new Set([
    'total_cloud_percent',
    'low_cloud_percent',
    'mid_cloud_percent',
    'high_cloud_percent'
  ]);

  const photographerLayerOrder = [    'total_cloud_percent','low_cloud_percent','mid_cloud_percent','high_cloud_percent',
    'precip_rate_mm_h','visibility_km','wind_speed_10m_m_s','wind_direction_10m_deg',
    'aerosol_optical_depth_550nm','pm2_5_ug_m3',
    'relative_humidity_2m_percent','temperature_2m_c','precip_total_mm','shortwave_flux_w_m2',
    'observed_cloud_mask','cloud_top_height_m','nighttime_lights_radiance_nw_cm2_sr'
  ];

  function datasetHasFrameForLayer(data,key,validTime){
    if(!data?.fields?.[key] || !data?.frames?.length) return false;
    if(!validTime) return true;
    return data.frames.some(f=>f.valid_time_utc===validTime);
  }

  // AUTO is photographer-first: choose the best available regional forecast
  // per layer, while keeping manual model selection available for comparison.
  function autoDataset(key=state.layer){
    if(key.startsWith('photography_')) return state.data;
    const validTime=state.data?.frames?.[state.frameIndex]?.valid_time_utc;
    const candidates=cloudLayers.has(key)
      ? [state.cwaData,state.jmaData,state.iconData,state.data]
      : [state.cwaData,state.jmaData,state.data,state.iconData];
    return candidates.find(data=>datasetHasFrameForLayer(data,key,validTime)) ||
      candidates.find(data=>Boolean(data?.fields?.[key])) ||
      state.data;
  }

  function baseFrame(){
    const timeline=timelineDataset();
    return timeline?.frames?.[state.frameIndex] || null;
  }

  function iconFrameForValidTime(validTime){
    if(!state.iconData || !validTime) return null;
    return state.iconData.frames.find(f => f.valid_time_utc===validTime) || null;
  }

  function activeDataset(key=state.layer){
    if(state.modelMode==='himawari' && state.himawariData) return state.himawariData;
    if(state.modelMode==='jma' && state.jmaData) return state.jmaData;
    if(state.modelMode==='cwa' && state.cwaData){
      return state.cwaData.fields[key] ? state.cwaData : state.cwaData;
    }
    if(state.modelMode==='icon' && state.iconData) return state.iconData;
    if(state.modelMode==='cams' && state.camsData) return state.camsData;
    if(state.modelMode==='viirs' && state.viirsData) return state.viirsData;
    if(state.modelMode==='gfs') return state.data;

    return autoDataset(key);
  }

  function activeFrame(key=state.layer){
    if(state.modelMode==='himawari' || state.modelMode==='jma' || state.modelMode==='cwa' || state.modelMode==='icon' || state.modelMode==='cams' || state.modelMode==='viirs' || state.modelMode==='gfs'){
      return timelineDataset()?.frames?.[state.frameIndex] || null;
    }
    const data=activeDataset(key);
    const validTime=baseFrame()?.valid_time_utc;
    if(data!==state.data && validTime){
      return data.frames?.find(f=>f.valid_time_utc===validTime) ||
        data.frames?.[nearestFrameIndex(data,validTime)] || null;
    }
    return baseFrame();
  }

  function activeQc(key=state.layer){
    if(state.modelMode==='himawari') return state.himawariQc;
    if(state.modelMode==='jma') return state.jmaQc;
    if(state.modelMode==='cwa') return state.cwaQc;
    if(state.modelMode==='icon') return state.iconQc;
    if(state.modelMode==='cams') return state.camsQc;
    if(state.modelMode==='viirs') return state.viirsQc;
    if(state.modelMode==='gfs') return state.qc;
    const data=activeDataset(key);
    if(data===state.cwaData) return state.cwaQc;
    if(data===state.jmaData) return state.jmaQc;
    if(data===state.iconData) return state.iconQc;
    return state.qc;
  }

  function frame(){ return activeFrame(state.layer); }

  function decodeValue(key, encoded, data=activeDataset(key)){
    if(encoded == null || !data?.fields?.[key]) return null;
    const meta = data.fields[key];
    const scale=Number.isFinite(meta.scale) ? meta.scale : 1;
    let value = encoded * scale;
    if(meta.wrap) value = ((value % meta.wrap) + meta.wrap) % meta.wrap;
    return value;
  }

  function decodedArray(key){
    const data=activeDataset(key);
    const active=activeFrame(key);
    if(!active || !active.values[key]) return [];
    return active.values[key].map(v => decodeValue(key,v,data));
  }
  function project(lon,lat){
    if(state.mapReady && state.map){
      const p=state.map.project([lon,lat]);
      return {x:p.x,y:p.y};
    }
    const v=state.view;
    return {
      x:(lon-v.leftlon)/(v.rightlon-v.leftlon)*canvas.clientWidth,
      y:(v.toplat-lat)/(v.toplat-v.bottomlat)*canvas.clientHeight
    };
  }

  // CL-WG-16: normalizedPiecewise / normalizedValue / interpolateStops /
  // cloudColorFor / cellOpacityFor / colorFor / layerOpacityCap all live in
  // assets/weather-map-palette.js (the single source shared with the CI-side
  // PNG prerender generator, so pre-rendered frames and live rendering can
  // never drift apart).

  function cloudLegendGradient(bands){
    return (bands||CLOUD_PERCENT_BANDS).flatMap(item=>[
      `${item.color} ${item.min}%`,
      `${item.color} ${item.max}%`
    ]).join(',');
  }

  function cloudLegendLabels(){
    return CLOUD_PERCENT_BREAKS.map((value,index)=>{
      const edge=index===0?' first':(index===CLOUD_PERCENT_BREAKS.length-1?' last':'');
      const row=index%2===0?' lower':' upper';
      const midpoint=value===50?' midpoint':'';
      return `<span class="cloud-tick${edge}${row}${midpoint}" style="left:${value}%">${value}%</span>`;
    }).join('');
  }

// CL-WG-16 continued: layerOpacityCap / cellOpacityFor / colorFor are in
  // assets/weather-map-palette.js (single source with the PNG prerender
  // generator).


  function fillWeatherPolygon(points,value,cfg,alphaMultiplier=1){
    ctx.beginPath();
    points.forEach((p,i)=>i===0?ctx.moveTo(p.x,p.y):ctx.lineTo(p.x,p.y));
    ctx.closePath();
    ctx.globalAlpha=state.weatherOpacity*layerOpacityCap(cfg)*cellOpacityFor(value,cfg)*alphaMultiplier;
    ctx.fillStyle=colorFor(value,cfg);
    ctx.fill();
  }

  // Smooth-field fast path (ported from the WeatherGrid V2 experiment).
  // Instead of filling thousands of interpolated sub-cell polygons per draw,
  // the active frame is rasterised once into a cols x rows offscreen ImageData
  // and upscaled with the browser's bilinear filtering. Per-cell alpha keeps
  // the same weatherOpacity * layerOpacityCap * cellOpacityFor math as the
  // polygon path; the opacity slider itself is applied via ctx.globalAlpha at
  // drawImage time so the cached raster survives slider moves.
  const SMOOTH_FIELD_MAX_SPAN_DEG=340;
  const COLOR_RGB_CACHE=new Map();
  let colorProbeCtx=null;

  function rgbFromCss(css){
    let hit=COLOR_RGB_CACHE.get(css);
    if(hit) return hit;
    if(!colorProbeCtx){
      colorProbeCtx=document.createElement('canvas').getContext('2d');
    }
    colorProbeCtx.clearRect(0,0,1,1);
    colorProbeCtx.fillStyle=css;
    colorProbeCtx.fillRect(0,0,1,1);
    const d=colorProbeCtx.getImageData(0,0,1,1).data;
    hit=[d[0],d[1],d[2],d[3]];
    COLOR_RGB_CACHE.set(css,hit);
    return hit;
  }

  const smoothFieldCache={key:null,canvas:null};

  function smoothFieldKey(data,layer){
    const frame=data?.frames?.[state.frameIndex]?.valid_time_utc||'';
    return `${data?.model||''}|${layer}|${frame}|${data?.grid?.rows||0}x${data?.grid?.cols||0}`;
  }

  function getSmoothFieldCanvas(data,vals,cfg,layer){
    const rows=data.grid.rows, cols=data.grid.cols;
    if(rows<2||cols<2) return null;
    const key=smoothFieldKey(data,layer);
    if(smoothFieldCache.key===key) return smoothFieldCache.canvas;
    const off=document.createElement('canvas');
    off.width=cols;
    off.height=rows;
    const octx=off.getContext('2d');
    const image=octx.createImageData(cols,rows);
    const cap=layerOpacityCap(cfg);
    for(let i=0;i<rows*cols;i++){
      const value=vals[i];
      if(value==null || !Number.isFinite(value)) continue; // transparent hole
      const rgb=rgbFromCss(colorFor(value,cfg));
      const alpha=state.weatherOpacity===undefined?1:
        Math.max(0,Math.min(1,state.weatherOpacity*cap*cellOpacityFor(value,cfg)));
      image.data[i*4]=rgb[0];
      image.data[i*4+1]=rgb[1];
      image.data[i*4+2]=rgb[2];
      image.data[i*4+3]=Math.round(alpha*255);
    }
    octx.putImageData(image,0,0);
    smoothFieldCache.key=key;
    smoothFieldCache.canvas=off;
    return off;
  }

  function drawSmoothField(data,vals,cfg,visibleView){
    const rows=data.grid.rows, cols=data.grid.cols;
    if(rows<2||cols<2) return false;
    const lats=data.grid.latitudes, lons=data.grid.longitudes;
    const latMin=Math.min(lats[0],lats[rows-1]);
    const latMax=Math.max(lats[0],lats[rows-1]);
    const lonMin=Math.min(lons[0],lons[cols-1]);
    const lonMax=Math.max(lons[0],lons[cols-1]);
    // Regional grids only: a near-global span would wrap the seam and change
    // global rendering behavior, so those keep the polygon path.
    if(lonMax-lonMin>SMOOTH_FIELD_MAX_SPAN_DEG) return false;
    const latStep=rows>1?Math.abs(lats[1]-lats[0]):.25;
    const lonStep=cols>1?Math.abs(lons[1]-lons[0]):.25;
    const centerLon=state.map&&state.mapReady
      ? state.map.getCenter().lng
      : (state.view.leftlon+state.view.rightlon)/2;
    const norm=lon=>{
      let v=Number(lon);
      while(v-centerLon>180) v-=360;
      while(v-centerLon<-180) v+=360;
      return v;
    };
    const west=norm(lonMin)-lonStep/2;
    const east=norm(lonMax)+lonStep/2;
    const north=latMax+latStep/2;
    const south=latMin-latStep/2;
    if(east-west<=0 || north-south<=0) return false;
    const nw=project(west,north);
    const se=project(east,south);
    const x=Math.min(nw.x,se.x);
    const y=Math.min(nw.y,se.y);
    const w=Math.abs(se.x-nw.x);
    const h=Math.abs(se.y-nw.y);
    if(!Number.isFinite(w)||!Number.isFinite(h)||w<4||h<4) return false;
    const field=getSmoothFieldCanvas(data,vals,cfg,state.layer);
    if(!field) return false;
    ctx.imageSmoothingEnabled=true;
    ctx.imageSmoothingQuality='high';
    ctx.drawImage(field,x,y,w,h);
    return true;
  }

  function bilinearValue(q00,q10,q01,q11,wx,wy){
    if([q00,q10,q01,q11].some(v=>!Number.isFinite(v))) return null;
    return q00*(1-wx)*(1-wy)+q10*wx*(1-wy)+
      q01*(1-wx)*wy+q11*wx*wy;
  }

  function windUv(speed,directionDeg){
    if(!Number.isFinite(directionDeg)) return null;
    const s=Number.isFinite(speed) ? Math.max(0,speed) : 1;
    const rad=directionDeg*Math.PI/180;
    // Meteorological direction is "from": u eastward, v northward.
    return {u:-s*Math.sin(rad),v:-s*Math.cos(rad)};
  }

  function directionFromUv(u,v){
    if(!Number.isFinite(u) || !Number.isFinite(v) || Math.hypot(u,v)<1e-9) return null;
    return ((Math.atan2(-u,-v)*180/Math.PI)%360+360)%360;
  }

  function bilinearWindDirection(d00,d10,d01,d11,s00,s10,s01,s11,wx,wy){
    const dirs=[d00,d10,d01,d11];
    if(dirs.some(v=>!Number.isFinite(v))) return null;
    const speeds=[s00,s10,s01,s11];
    const uv=dirs.map((d,i)=>windUv(Number.isFinite(speeds[i])?speeds[i]:1,d));
    const u=bilinearValue(uv[0].u,uv[1].u,uv[2].u,uv[3].u,wx,wy);
    const v=bilinearValue(uv[0].v,uv[1].v,uv[2].v,uv[3].v,wx,wy);
    return directionFromUv(u,v);
  }

  function visibleAxisRange(values,minValue,maxValue,pad=1){
    let first=-1,last=-1;
    for(let i=0;i<values.length;i++){
      const v=values[i];
      if(v>=minValue && v<=maxValue){
        if(first<0) first=i;
        last=i;
      }
    }
    if(first<0){
      // A viewport can sit between two grid centers. Find the nearest center
      // and keep a padded slice so cell edges/interpolation still render.
      let nearest=0,best=Infinity;
      const target=(minValue+maxValue)/2;
      for(let i=0;i<values.length;i++){
        const d=Math.abs(values[i]-target);
        if(d<best){best=d;nearest=i;}
      }
      first=last=nearest;
    }
    return [Math.max(0,first-pad),Math.min(values.length-1,last+pad)];
  }

  function visibleGridRange(data,visibleView,pad=1){
    const [row0,row1]=visibleAxisRange(
      data.grid.latitudes,visibleView.bottomlat,visibleView.toplat,pad
    );
    const [col0,col1]=visibleAxisRange(
      data.grid.longitudes,visibleView.leftlon,visibleView.rightlon,pad
    );
    return {row0,row1,col0,col1};
  }

  function drawNearestCells(data,vals,cfg,visibleView){
    const rows=data.grid.rows, cols=data.grid.cols;
    const lats=data.grid.latitudes, lons=data.grid.longitudes;
    const lonStep=cols>1 ? Math.abs(lons[1]-lons[0]) : .25;
    const latStep=rows>1 ? Math.abs(lats[1]-lats[0]) : .25;
    const {row0,row1,col0,col1}=visibleGridRange(data,visibleView,1);
    let drawn=0;
    for(let r=row0;r<=row1;r++){
      for(let c=col0;c<=col1;c++){
        const lon=lons[c], lat=lats[r];
        const left=lon-lonStep/2, right=lon+lonStep/2;
        const top=lat+latStep/2, bottom=lat-latStep/2;
        if(right < visibleView.leftlon || left > visibleView.rightlon ||
           top < visibleView.bottomlat || bottom > visibleView.toplat) continue;
        fillWeatherPolygon([
          project(left,top),project(right,top),
          project(right,bottom),project(left,bottom)
        ],vals[r*cols+c],cfg);
        drawn++;
      }
    }
    return drawn;
  }

  function drawBilinearSubcells(data,vals,cfg,visibleView){
    const rows=data.grid.rows, cols=data.grid.cols;
    const lats=data.grid.latitudes, lons=data.grid.longitudes;
    if(rows<2 || cols<2){
      return drawNearestCells(data,vals,cfg,visibleView);
    }

    // Provider-independent display interpolation:
    // GFS 0.25° -> 4x4, ICON 0.125° -> 2x2, CWA browser grid 0.03° -> 1x1.
    // This is display smoothing only; native model provenance stays visible.
    const lonStep=Math.abs(lons[1]-lons[0]);
    const subdivisions=lonStep>=.20 ? 4 : (lonStep>=.10 ? 2 : 1);

    const {row0,row1,col0,col1}=visibleGridRange(data,visibleView,1);
    const maxRow=Math.min(rows-2,row1);
    const maxCol=Math.min(cols-2,col1);
    let drawn=0;
    for(let r=Math.min(row0,maxRow);r<=maxRow;r++){
      for(let c=Math.min(col0,maxCol);c<=maxCol;c++){
        const lon0=lons[c], lon1=lons[c+1];
        const lat0=lats[r], lat1=lats[r+1];
        const left=Math.min(lon0,lon1), right=Math.max(lon0,lon1);
        const bottom=Math.min(lat0,lat1), top=Math.max(lat0,lat1);
        if(right < visibleView.leftlon || left > visibleView.rightlon ||
           top < visibleView.bottomlat || bottom > visibleView.toplat) continue;

        const q00=vals[r*cols+c];
        const q10=vals[r*cols+c+1];
        const q01=vals[(r+1)*cols+c];
        const q11=vals[(r+1)*cols+c+1];

        for(let sy=0;sy<subdivisions;sy++){
          for(let sx=0;sx<subdivisions;sx++){
            const x0=sx/subdivisions, x1=(sx+1)/subdivisions;
            const y0=sy/subdivisions, y1=(sy+1)/subdivisions;
            const wx=(x0+x1)/2, wy=(y0+y1)/2;
            const value=bilinearValue(q00,q10,q01,q11,wx,wy);
            if(value==null) continue;

            const subLon0=lon0+(lon1-lon0)*x0;
            const subLon1=lon0+(lon1-lon0)*x1;
            const subLat0=lat0+(lat1-lat0)*y0;
            const subLat1=lat0+(lat1-lat0)*y1;
            fillWeatherPolygon([
              project(subLon0,subLat0),project(subLon1,subLat0),
              project(subLon1,subLat1),project(subLon0,subLat1)
            ],value,cfg);
            drawn++;
          }
        }
      }
    }
    return drawn;
  }

  // CL-UI-113: the CL-WG-26 50% cloud threshold contour (yellow dashed
  // canvas stroke over open sea) is REMOVED. Owner root-cause ruling: three
  // consecutive reports (CL-WG-25, CL-UI-107, CL-UI-113) read the dashed
  // yellow shapes over open sea as basemap noise / admin boundaries —
  // A/B headless proof (hide every style layer candidate: boundary_2/3,
  // boundary_disputed, park, park_outline) showed the dashes persist and
  // vanish only when this canvas contour is disabled. Its zoom gate only
  // suppressed the <6 zoom degenerate case; at zoom>=6 over open sea the
  // marching-squares contours still read as polygon "boundary" noise.
  // The 50% hinge stays legible via the legend gradient + cursor readout.

  function drawCircularDirectionSubcells(data,directions,speeds,cfg,visibleView){
    const rows=data.grid.rows, cols=data.grid.cols;
    const lats=data.grid.latitudes, lons=data.grid.longitudes;
    if(rows<2 || cols<2){
      return drawNearestCells(data,directions,cfg,visibleView);
    }
    const lonStep=Math.abs(lons[1]-lons[0]);
    const subdivisions=lonStep>=.20 ? 4 : (lonStep>=.10 ? 2 : 1);
    let drawn=0;
    for(let r=0;r<rows-1;r++){
      for(let c=0;c<cols-1;c++){
        const lon0=lons[c], lon1=lons[c+1], lat0=lats[r], lat1=lats[r+1];
        const left=Math.min(lon0,lon1), right=Math.max(lon0,lon1);
        const bottom=Math.min(lat0,lat1), top=Math.max(lat0,lat1);
        if(right < visibleView.leftlon || left > visibleView.rightlon ||
           top < visibleView.bottomlat || bottom > visibleView.toplat) continue;
        const i00=r*cols+c, i10=i00+1, i01=(r+1)*cols+c, i11=i01+1;
        for(let sy=0;sy<subdivisions;sy++){
          for(let sx=0;sx<subdivisions;sx++){
            const x0=sx/subdivisions, x1=(sx+1)/subdivisions;
            const y0=sy/subdivisions, y1=(sy+1)/subdivisions;
            const wx=(x0+x1)/2, wy=(y0+y1)/2;
            const value=bilinearWindDirection(
              directions[i00],directions[i10],directions[i01],directions[i11],
              speeds[i00],speeds[i10],speeds[i01],speeds[i11],wx,wy
            );
            if(value==null) continue;
            const subLon0=lon0+(lon1-lon0)*x0, subLon1=lon0+(lon1-lon0)*x1;
            const subLat0=lat0+(lat1-lat0)*y0, subLat1=lat0+(lat1-lat0)*y1;
            fillWeatherPolygon([
              project(subLon0,subLat0),project(subLon1,subLat0),
              project(subLon1,subLat1),project(subLon0,subLat1)
            ],value,cfg);
            drawn++;
          }
        }
      }
    }
    return drawn;
  }

  function drawProviderBoundary(data){
    // CL-UI-108 (owner): the dashed "current data-source coverage" box is an
    // internal aid users never asked for — not drawn by default. The opt-in
    // display switch lives in the ⓘ data dialog (state.showCoverageOutline,
    // default OFF); when off this is a strict no-op for every layer/model.
    if(!state.showCoverageOutline) return;
    const b=normalizeViewBbox(data?.bbox);
    if(!b) return;
    const points=[
      project(b.leftlon,b.toplat),project(b.rightlon,b.toplat),
      project(b.rightlon,b.bottomlat),project(b.leftlon,b.bottomlat)
    ];
    ctx.save();
    ctx.beginPath();
    points.forEach((p,i)=>i===0?ctx.moveTo(p.x,p.y):ctx.lineTo(p.x,p.y));
    ctx.closePath();
    ctx.strokeStyle='rgba(125,211,252,.52)';
    ctx.lineWidth=1.25;
    ctx.setLineDash([6,5]);
    ctx.stroke();
    ctx.restore();
  }

  function draw(){
    const data=activeDataset(state.layer);
    const cfg=layerConfig[state.layer];
    const vals=decodedArray(state.layer);
    const size=syncCanvasSize();
    const visibleView=renderViewBbox();

    ctx.clearRect(0,0,size.width,size.height);
    if(!state.mapReady){
      ctx.fillStyle='#07101f';
      ctx.fillRect(0,0,size.width,size.height);
    }

    ctx.save();
    // CL-WG-18: track whether the data layer actually painted anything this
    // frame, so the QC panel can tell the truth when nothing rendered
    // (e.g. basemap timeout + Canvas fallback with no drawable field).
    let fieldDrawn=0;
    if(isObservationMode()){
      // Himawari presentation-grid values are observations/retrievals.
      // Do not synthesize intermediate satellite values with forecast-style interpolation.
      fieldDrawn=drawNearestCells(data,vals,cfg,visibleView);
    }else if(/^wind_direction_(10m|[0-9]{3}hpa)_deg$/.test(state.layer)){
      const speeds=decodedArray('wind_speed_10m_m_s');
      fieldDrawn=drawCircularDirectionSubcells(data,vals,speeds,cfg,visibleView);
    }else if(drawPngFrame(data,cfg,visibleView)){
      // CL-WG-16: pre-rendered frame pasted; per-cell palette/alpha baked at
      // CI time from the shared palette module. JSON values (loaded in the
      // background) still power the cloud contour and cursor readout below.
      fieldDrawn=1;
    }else if(!drawSmoothField(data,vals,cfg,visibleView)){
      fieldDrawn=drawBilinearSubcells(data,vals,cfg,visibleView);
    }
    state.lastDataRendered=fieldDrawn>0;
    // CL-UI-109 (P2-4): 此刻畫布僅含欄位（畫布已於繪製前清空、grid／景點未疊），
    // 真實複核 alpha — 之後 QC 徽章以此對齊實際繪製狀態。
    state.lastCanvasPainted=canvasHasFieldPaint();
    ctx.restore();

    // CL-UI-113: the 50% threshold contour draw was removed (owner root
    // cause of the recurring "yellow dashed line" reports); the gate probe
    // hook is retired with it. See the note above drawCircularDirectionSubcells.

    drawProviderBoundary(data);
    if(!state.mapReady) drawGrid();
    drawWindVectors();
    drawCoverage();
    drawSpots();
  }

  function windVectorStep(){
    const compactUi=window.matchMedia('(max-width:720px)').matches;
    if(state.mapReady && state.map){
      const zoom=state.map.getZoom();
      if(compactUi){
        if(zoom>=8) return 2;
        if(zoom>=6.4) return 3;
        return 4;
      }
      if(zoom>=8) return 1;
      if(zoom>=6.4) return 2;
      return 3;
    }
    const span=Math.max(
      state.view.rightlon-state.view.leftlon,
      state.view.toplat-state.view.bottomlat
    );
    if(span<1.2) return 1;
    if(span<3.2) return 2;
    return 3;
  }

  function strokeWindArrow(sx,sy,ex,ey,stroke,width){
    const angle=Math.atan2(ey-sy,ex-sx);
    const head=5.5;
    ctx.beginPath();
    ctx.moveTo(sx,sy);
    ctx.lineTo(ex,ey);
    ctx.lineTo(
      ex-head*Math.cos(angle-Math.PI/6),
      ey-head*Math.sin(angle-Math.PI/6)
    );
    ctx.moveTo(ex,ey);
    ctx.lineTo(
      ex-head*Math.cos(angle+Math.PI/6),
      ey-head*Math.sin(angle+Math.PI/6)
    );
    ctx.strokeStyle=stroke;
    ctx.lineWidth=width;
    ctx.stroke();
  }

  function drawWindVectors(){
    state.lastWindVectorCount=0;
    // CL-WG-15: wind-direction color fields always carry a faint flow-arrow
    // overlay (arrows point toward the motion) drawn from the layer's own
    // angle field; the 10 m wind-speed layer keeps its toggle-driven vectors.
    if(isWindDirectionLayer()) drawDirectionFlowArrows();
    if(!state.windVectors && !isWindLayer()) return;
    const data=activeDataset('wind_speed_10m_m_s');
    if(!data?.fields?.wind_speed_10m_m_s ||
       !data?.fields?.wind_direction_10m_deg) return;

    const speeds=decodedArray('wind_speed_10m_m_s');
    const directions=decodedArray('wind_direction_10m_deg');
    const rows=data.grid.rows, cols=data.grid.cols;
    const lats=data.grid.latitudes, lons=data.grid.longitudes;
    const visible=renderViewBbox();
    const step=windVectorStep();
    const compactUi=window.matchMedia('(max-width:720px)').matches;
    // High-resolution providers (for example CWA WRF 3 km) can still produce
    // a visually solid field even after grid decimation. Enforce a minimum
    // screen-space separation so vectors remain readable at every zoom level.
    const minVectorSpacingPx=compactUi?30:34;
    const occupiedVectorCells=new Set();

    ctx.save();
    ctx.lineCap='round';
    ctx.lineJoin='round';

    for(let r=0;r<rows;r+=step){
      for(let c=0;c<cols;c+=step){
        const i=r*cols+c;
        const speed=speeds[i], direction=directions[i];
        if(!Number.isFinite(speed) || !Number.isFinite(direction) || speed<0.5) continue;

        const lon=lons[c], lat=lats[r];
        if(lon<visible.leftlon || lon>visible.rightlon ||
           lat<visible.bottomlat || lat>visible.toplat) continue;

        const p=project(lon,lat);
        const bucketX=Math.floor(p.x/minVectorSpacingPx);
        const bucketY=Math.floor(p.y/minVectorSpacingPx);
        const bucketKey=`${bucketX}:${bucketY}`;
        if(occupiedVectorCells.has(bucketKey)) continue;
        occupiedVectorCells.add(bucketKey);

        const length=(compactUi?9:11)+Math.min(speed/20,1)*(compactUi?13:17);
        // Normalized provider direction is meteorological "from". Arrow points toward motion.
        const toward=((direction+180)%360)*Math.PI/180;
        const dx=Math.sin(toward)*length/2;
        const dy=-Math.cos(toward)*length/2;
        const sx=p.x-dx, sy=p.y-dy, ex=p.x+dx, ey=p.y+dy;

        strokeWindArrow(sx,sy,ex,ey,'rgba(2,6,23,.72)',compactUi?3.5:4.5);
        strokeWindArrow(sx,sy,ex,ey,'rgba(224,242,254,.94)',compactUi?1.6:2);
        state.lastWindVectorCount+=1;
      }
    }
    ctx.restore();
  }

  // CL-WG-15: faint flow-arrow overlay on wind-direction color fields.
  // Shares the speed-layer conventions (windVectorStep sampling, screen-space
  // occupancy buckets, meteorological "from" angle flipped toward the motion)
  // but draws thinner, sparser and dimmer so the direction color field stays
  // the primary reading.
  function drawDirectionFlowArrows(){
    const dirKey=state.layer;
    const data=activeDataset(dirKey);
    if(!data?.fields?.[dirKey] || !data?.grid) return;
    const directions=decodedArray(dirKey);
    if(!directions.length) return;
    const rows=data.grid.rows, cols=data.grid.cols;
    const lats=data.grid.latitudes, lons=data.grid.longitudes;
    // Speed magnitude is optional: use it only when it comes from the SAME
    // dataset (same grid) as the direction field; otherwise draw fixed-length
    // direction-only arrows.
    const speedKey=windDirectionSpeedKey(dirKey);
    const speeds=data.fields[speedKey] ? decodedArray(speedKey) : null;
    const usableSpeeds=(speeds && speeds.length===rows*cols) ? speeds : null;

    const visible=renderViewBbox();
    const step=windVectorStep();
    const compactUi=window.matchMedia('(max-width:720px)').matches;
    const minArrowSpacingPx=compactUi?36:40;
    const occupiedArrowCells=new Set();

    ctx.save();
    ctx.lineCap='round';
    ctx.lineJoin='round';

    for(let r=0;r<rows;r+=step){
      for(let c=0;c<cols;c+=step){
        const i=r*cols+c;
        const direction=directions[i];
        if(!Number.isFinite(direction)) continue;
        const speed=usableSpeeds?usableSpeeds[i]:NaN;
        if(usableSpeeds && (!Number.isFinite(speed) || speed<0.5)) continue;

        const lon=lons[c], lat=lats[r];
        if(lon<visible.leftlon || lon>visible.rightlon ||
           lat<visible.bottomlat || lat>visible.toplat) continue;

        const p=project(lon,lat);
        const bucketX=Math.floor(p.x/minArrowSpacingPx);
        const bucketY=Math.floor(p.y/minArrowSpacingPx);
        const bucketKey=`${bucketX}:${bucketY}`;
        if(occupiedArrowCells.has(bucketKey)) continue;
        occupiedArrowCells.add(bucketKey);

        const speedScale=(Number.isFinite(speed)?speed:10)/20;
        const length=(compactUi?8:10)+Math.min(speedScale,1)*(compactUi?10:13);
        // Normalized provider direction is meteorological "from". Arrow points toward motion.
        const toward=((direction+180)%360)*Math.PI/180;
        const dx=Math.sin(toward)*length/2;
        const dy=-Math.cos(toward)*length/2;
        const sx=p.x-dx, sy=p.y-dy, ex=p.x+dx, ey=p.y+dy;

        strokeWindArrow(sx,sy,ex,ey,'rgba(2,6,23,.45)',compactUi?2.4:3);
        strokeWindArrow(sx,sy,ex,ey,'rgba(241,245,249,.68)',compactUi?1.1:1.4);
        state.lastWindVectorCount+=1;
      }
    }
    ctx.restore();
  }

  function drawGrid(){
    const v=state.view;
    const width=canvas.clientWidth,height=canvas.clientHeight;
    ctx.save();
    ctx.strokeStyle='rgba(226,232,240,.18)';
    ctx.fillStyle='rgba(226,232,240,.72)';
    ctx.font='18px -apple-system, sans-serif';
    ctx.lineWidth=1;
    const lonStart=Math.ceil(v.leftlon);
    for(let lon=lonStart;lon<=v.rightlon;lon++){
      const p=project(lon,v.bottomlat);
      ctx.beginPath();ctx.moveTo(p.x,0);ctx.lineTo(p.x,height);ctx.stroke();
      ctx.fillText(`${lon}°E`,p.x+4,22);
    }
    const latStart=Math.ceil(v.bottomlat);
    for(let lat=latStart;lat<=v.toplat;lat++){
      const p=project(v.leftlon,lat);
      ctx.beginPath();ctx.moveTo(0,p.y);ctx.lineTo(width,p.y);ctx.stroke();
      ctx.fillText(`${lat}°N`,6,p.y-5);
    }
    ctx.restore();
  }

  function destination(lat,lon,bearingDeg,distanceKm){
    const R=6371.0088;
    const b=bearingDeg*Math.PI/180;
    const d=distanceKm/R;
    const lat1=lat*Math.PI/180, lon1=lon*Math.PI/180;
    const lat2=Math.asin(
      Math.sin(lat1)*Math.cos(d)+Math.cos(lat1)*Math.sin(d)*Math.cos(b)
    );
    const lon2=lon1+Math.atan2(
      Math.sin(b)*Math.sin(d)*Math.cos(lat1),
      Math.cos(d)-Math.sin(lat1)*Math.sin(lat2)
    );
    return {lat:lat2*180/Math.PI,lon:((lon2*180/Math.PI+540)%360)-180};
  }

  function sectorBearings(start,end){
    const s=((Number(start)%360)+360)%360;
    const raw=Number(end)-Number(start);
    let span=((Number(end)-s)%360+360)%360;
    if(Math.abs(raw)>=359.999) span=360;
    const count=Math.max(1,Math.ceil(span/6));
    return Array.from({length:count+1},(_,i)=>(s+span*i/count)%360);
  }

  // CL-WG-30: month-calibrated light wedges (CL-DATA-13 sectors mechanism).
  // A coverage geometry may declare `sectors_monthly`: 12
  // {arc_center_deg, arc_half_width_deg} entries in Jan..Dec order (the
  // same semantics as the V2 evaluator's sectors[month-1]). The wedge is
  // resolved to the CURRENT Asia/Taipei month at draw time.
  function resolvedSectorArc(g){
    if(g && Array.isArray(g.sectors_monthly) && g.sectors_monthly.length===12){
      const m=Number(new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Taipei',month:'numeric'}).format(new Date()));
      const arc=g.sectors_monthly[m-1];
      if(arc && Number.isFinite(arc.arc_center_deg) && Number.isFinite(arc.arc_half_width_deg)){
        return {start:arc.arc_center_deg-arc.arc_half_width_deg,end:arc.arc_center_deg+arc.arc_half_width_deg};
      }
      return null;
    }
    return {start:g.azimuth_start_deg,end:g.azimuth_end_deg};
  }

  function cameraById(op,id){
    return (op.camera_zones||[]).find(c=>c.viewpoint_id===id) || null;
  }

  function geometryOrigin(geometry,op){
    if(Number.isFinite(Number(geometry.origin_lat)) && Number.isFinite(Number(geometry.origin_lon))){
      return {lat:Number(geometry.origin_lat),lon:Number(geometry.origin_lon)};
    }
    const camera=cameraById(op,geometry.origin_viewpoint_id);
    if(camera && Number.isFinite(Number(camera.lat)) && Number.isFinite(Number(camera.lon))){
      return {lat:Number(camera.lat),lon:Number(camera.lon)};
    }
    return null;
  }

  function drawPath(points,{stroke,fill=null,dashed=false,width=3,close=false}){
    if(!points.length) return;
    ctx.save();
    ctx.beginPath();
    points.forEach((pt,i)=>{
      const p=project(pt.lon,pt.lat);
      if(i===0) ctx.moveTo(p.x,p.y); else ctx.lineTo(p.x,p.y);
    });
    if(close) ctx.closePath();
    if(fill){ctx.fillStyle=fill;ctx.fill();}
    ctx.strokeStyle=stroke;
    ctx.lineWidth=width;
    ctx.setLineDash(dashed?[10,8]:[]);
    ctx.stroke();
    ctx.restore();
  }

  function drawGeometry(item,op,kind){
    const g=item?.geometry;
    if(!g) return;
    const subject=kind==='subject';
    const stroke=subject?'rgba(251,146,60,.95)':'rgba(34,211,238,.95)';
    const fill=subject?'rgba(251,146,60,.10)':'rgba(34,211,238,.08)';
    const dashed=!subject;

    if(g.type==='point'){
      const p=project(Number(g.lon),Number(g.lat));
      ctx.save();
      ctx.strokeStyle=stroke;ctx.lineWidth=3;ctx.setLineDash(dashed?[8,6]:[]);
      ctx.strokeRect(p.x-7,p.y-7,14,14);ctx.restore();
      return;
    }

    if(g.type==='bbox'){
      const points=[
        {lon:Number(g.west),lat:Number(g.south)},
        {lon:Number(g.east),lat:Number(g.south)},
        {lon:Number(g.east),lat:Number(g.north)},
        {lon:Number(g.west),lat:Number(g.north)}
      ];
      drawPath(points,{stroke,fill,dashed,width:3,close:true});
      return;
    }

    if(g.type==='polygon'){
      const points=(g.coordinates||[]).map(([lon,lat])=>({lon:Number(lon),lat:Number(lat)}));
      drawPath(points,{stroke,fill,dashed,width:3,close:true});
      return;
    }

    if(g.type==='corridor'){
      const points=(g.coordinates||[]).map(([lon,lat])=>({lon:Number(lon),lat:Number(lat)}));
      drawPath(points,{stroke,dashed,width:5,close:false});
      return;
    }

    if(g.type==='sector'){
      const origin=geometryOrigin(g,op);
      if(!origin) return;
      const arc=resolvedSectorArc(g);
      if(!arc) return;
      const bearings=sectorBearings(arc.start,arc.end);
      const maxRange=Number(g.max_range_km||0);
      const minRange=Number(g.min_range_km||0);
      const outer=bearings.map(b=>destination(origin.lat,origin.lon,b,maxRange));
      let points;
      if(minRange>0){
        const inner=[...bearings].reverse().map(b=>destination(origin.lat,origin.lon,b,minRange));
        points=[...outer,...inner];
      }else{
        points=[origin,...outer];
      }
      drawPath(points,{stroke,fill,dashed,width:3,close:true});
    }
  }

  // CL-WG-20: Windy-style particle flow animation over wind-direction color
  // fields. The particles are advected by the ACTIVE dataset's own u/v vector
  // components (single source, never re-derived from the wrapped angle), drawn
  // on a dedicated transparent canvas so the trail fade never touches the
  // color field. Neutral light strokes only - no hue - so the direction color
  // wheel semantics stay untouched. Off by default; the loop self-stops the
  // moment the layer/field is no longer available (leaving the layer stops
  // the animation and the battery drain).
  function windParticleUvKeys(layer){
    layer=layer===undefined?state.layer:layer;
    const m=/^wind_direction_([0-9]{3})hpa_deg$/.exec(layer);
    const level=m?`${m[1]}hpa`:'10m';
    return {u:`wind_u_${level}_m_s`,v:`wind_v_${level}_m_s`};
  }

  function windParticleField(layer){
    layer=layer===undefined?state.layer:layer;
    const keys=windParticleUvKeys(layer);
    // CL-WG-24 root cause: in AUTO model mode activeDataset(wind_direction)
    // resolves to the regional bundle (CWA/JMA has its own direction field),
    // while the u/v sidecar merges into the GFS dataset (activeGfsDataset).
    // Decoding from activeDataset() therefore never saw u/v and the start
    // gate stayed false forever. Particles are GFS-only: always read the
    // field from the exact dataset object the sidecar merges into.
    const data=activeGfsDataset();
    if(!data?.grid?.latitudes || !data?.grid?.longitudes) return null;
    if(!data?.fields?.[keys.u] || !data?.fields?.[keys.v]) return null;
    const frame=data.frames?.[state.frameIndex] || null;
    if(!frame?.values?.[keys.u] || !frame?.values?.[keys.v]) return null;
    const u=frame.values[keys.u].map(v=>decodeValue(keys.u,v,data));
    const v=frame.values[keys.v].map(v=>decodeValue(keys.v,v,data));
    if(!u.length || u.length!==v.length) return null;
    return {data,u,v,rows:data.grid.rows,cols:data.grid.cols,
      lats:data.grid.latitudes,lons:data.grid.longitudes};
  }

  function windParticleAvailable(layer){
    layer=layer===undefined?state.layer:layer;
    return Boolean(windParticleField(layer));
  }

  // ===== CL-WG-22: on-demand u/v sidecar =====
  // CL-DATA-08 merged the eight u/v fields into every main GFS bundle and
  // doubled the mobile load (tw 19.4 MB -> 43.9 MB) even though the particle
  // animation defaults OFF. The fields now live in a per-region sidecar
  // (gfs_<region>_wind_uv_sidecar.json, identical bbox/grid/frame structure)
  // that is fetched only when the particle switch is turned ON, then merged
  // into the active GFS dataset frame-by-frame. The default map load never
  // downloads it; a missing/failed sidecar honestly degrades to "no
  // particles" and never blocks the main map.
  const WIND_UV_SIDECAR_CACHE_MAX=3;

  function windUvSidecarPath(region=state.region){
    return region==='tw'
      ? 'gfs_tw_wind_uv_sidecar.json'
      : `gfs_${region}_wind_uv_sidecar.json`;
  }

  // Only the GFS region bundle ships a u/v sidecar (CL-DATA-08 scope);
  // regional products (CWA/JMA) stay particle-less as before.
  function activeGfsDataset(){
    return (state.modelMode==='gfs' || state.modelMode==='auto')
      ? state.data : null;
  }

  function windUvSidecarNeeded(){
    const data=activeGfsDataset();
    if(!data?.grid?.latitudes || !data?.fields) return false;
    const keys=windParticleUvKeys();
    return !(data.fields[keys.u] && data.fields[keys.v]);
  }

  function windUvSidecarCacheKey(data){
    return `${state.region}:${JSON.stringify(data?.cycle ?? null)}`;
  }

  function rememberWindUvSidecar(cacheKey, value){
    if(state.windUvSidecars.has(cacheKey)) state.windUvSidecars.delete(cacheKey);
    state.windUvSidecars.set(cacheKey, value);
    while(state.windUvSidecars.size > WIND_UV_SIDECAR_CACHE_MAX){
      const oldest=state.windUvSidecars.keys().next().value;
      state.windUvSidecars.delete(oldest);
    }
  }

  function mergeWindUvSidecar(data, keys, sidecar){
    // Merge every u/v field the sidecar carries (10 m + 925/850/700 hPa) so
    // switching between wind-direction levels never triggers a refetch.
    for(const [key,meta] of Object.entries(sidecar.fields)){
      data.fields[key]=meta;
    }
    sidecar.frames.forEach((frame,i)=>{
      const target=data.frames[i];
      if(target && target.valid_time_utc===frame.valid_time_utc){
        for(const [key,values] of Object.entries(frame.values)){
          target.values[key]=values;
        }
      }
    });
  }

  async function ensureWindUvSidecar(){
    const data=activeGfsDataset();
    if(!data) return false;
    const keys=windParticleUvKeys();
    if(data.fields[keys.u] && data.fields[keys.v]) return true;
    const cacheKey=windUvSidecarCacheKey(data);
    const cached=state.windUvSidecars.get(cacheKey);
    if(cached && cached!=='failed'){
      mergeWindUvSidecar(data, keys, cached);
      state.windUvSidecarState='ready';
      return true;
    }
    if(cached==='failed') return false;
    state.windUvSidecarState='loading';
    syncWindParticleControl();
    try{
      const sidecar=await fetchVersioned(windUvSidecarPath());
      // Contract gate: ANY structural mismatch with the main bundle is an
      // honest refusal — never a silent guess or partial merge.
      if(!sidecar?.fields?.[keys.u] || !sidecar?.fields?.[keys.v]
        || JSON.stringify(sidecar.bbox)!==JSON.stringify(data.bbox)
        || JSON.stringify(sidecar.grid)!==JSON.stringify(data.grid)
        || JSON.stringify(sidecar.cycle)!==JSON.stringify(data.cycle)
        || !Array.isArray(sidecar.frames)
        || sidecar.frames.length!==data.frames.length
        || sidecar.frames.some((f,i)=>f.forecast_hour!==data.frames[i].forecast_hour
          || f.valid_time_utc!==data.frames[i].valid_time_utc)){
        throw new Error('wind u/v sidecar contract mismatch');
      }
      mergeWindUvSidecar(data, keys, sidecar);
      rememberWindUvSidecar(cacheKey, sidecar);
      state.windUvSidecarState='ready';
      return true;
    }catch(err){
      console.warn('wind u/v sidecar unavailable', err);
      rememberWindUvSidecar(cacheKey, 'failed');
      state.windUvSidecarState='failed';
      return false;
    }
  }

  function particleFieldSignature(){
    const f=state.particleField;
    return f ? `${state.layer}:${f.data.model||''}:${state.frameIndex}` : null;
  }

  function ensureParticleCanvas(){
    if(state.particleCanvas && document.body.contains(state.particleCanvas)){
      return state.particleCanvas;
    }
    const el=document.createElement('canvas');
    el.id='weather-particle-canvas';
    el.setAttribute('aria-hidden','true');
    canvas.parentNode.insertBefore(el,canvas.nextSibling);
    state.particleCanvas=el;
    state.particleCtx=el.getContext('2d');
    return el;
  }

  function syncParticleCanvasSize(pctx,pcanvas){
    const rect=canvas.getBoundingClientRect();
    const dpr=Math.min(window.devicePixelRatio||1,2);
    const width=Math.max(1,Math.round(rect.width*dpr));
    const height=Math.max(1,Math.round(rect.height*dpr));
    if(pcanvas.width!==width || pcanvas.height!==height){
      pcanvas.width=width;
      pcanvas.height=height;
    }
    pctx.setTransform(dpr,0,0,dpr,0,0);
    return rect;
  }

  function particleTargetCount(rect){
    const compactUi=window.matchMedia('(max-width:720px)').matches;
    const area=Math.max(1,rect.width*rect.height);
    const base=Math.round(area/2600);
    // 390 px phones run at roughly half the desktop density; desktop is
    // capped so a 4K window cannot spawn an unbounded particle swarm.
    const count=compactUi?Math.round(base*0.5):base;
    return Math.max(48,Math.min(compactUi?220:640,count));
  }

  function sampleParticleUv(field,lat,lon){
    const rows=field.rows,cols=field.cols,lats=field.lats,lons=field.lons;
    if(lon<lons[0]||lon>lons[cols-1]||lat<Math.min(lats[0],lats[rows-1])||
       lat>Math.max(lats[0],lats[rows-1])) return null;
    const fr=(lat-lats[0])/(lats[rows-1]-lats[0])*(rows-1);
    const fc=(lon-lons[0])/(lons[cols-1]-lons[0])*(cols-1);
    let r0=Math.floor(fr),c0=Math.floor(fc);
    r0=Math.max(0,Math.min(rows-2,r0));
    c0=Math.max(0,Math.min(cols-2,c0));
    const wy=fr-r0,wx=fc-c0;
    const i00=r0*cols+c0,i10=i00+1,i01=i00+cols,i11=i01+1;
    const a=field.u[i00],b=field.u[i10],c=field.u[i01],d=field.u[i11];
    const e=field.v[i00],f2=field.v[i10],g=field.v[i01],h=field.v[i11];
    if(![a,b,c,d,e,f2,g,h].every(Number.isFinite)) return null;
    return {
      u:(a*(1-wx)+b*wx)*(1-wy)+(c*(1-wx)+d*wx)*wy,
      v:(e*(1-wx)+f2*wx)*(1-wy)+(g*(1-wx)+h*wx)*wy
    };
  }

  function spawnParticle(field,rect){
    const lats=field.lats,lons=field.lons;
    const latMin=Math.min(lats[0],lats[field.rows-1]);
    const latMax=Math.max(lats[0],lats[field.rows-1]);
    const visible=renderViewBbox();
    const lonMin=Math.max(visible.leftlon,lons[0]);
    const lonMax=Math.min(visible.rightlon,lons[field.cols-1]);
    const laMin=Math.max(visible.bottomlat,latMin);
    const laMax=Math.min(visible.toplat,latMax);
    const lat=laMin+Math.random()*(laMax-laMin);
    const lon=lonMin+Math.random()*(lonMax-lonMin);
    return {lat,lon,age:0,life:60+Math.random()*90};
  }

  function particleLoop(ts){
    state.particleRaf=null;
    // Self-stop: leaving the wind-direction layer, losing the u/v field, or
    // hiding the tab all end the animation loop (energy rule).
    if(!state.windParticles || !isWindDirectionLayer() || document.hidden){
      stopWindParticles();
      return;
    }
    if(!state.particleField) state.particleField=windParticleField();
    const field=state.particleField;
    if(!field){ stopWindParticles(); return; }
    const signature=particleFieldSignature();
    if(signature!==state.particleFieldKey){
      state.particleFieldKey=signature;
      state.particles=null;
    }
    const pcanvas=ensureParticleCanvas();
    const pctx=state.particleCtx;
    const rect=syncParticleCanvasSize(pctx,pcanvas);
    if(!state.particles || state.particles.length!==particleTargetCount(rect)){
      const count=particleTargetCount(rect);
      state.particles=Array.from({length:count},()=>spawnParticle(field,rect));
      pctx.clearRect(0,0,pcanvas.width,pcanvas.height);
    }
    const dt=state.particleLastTs
      ?Math.min(Math.max((ts-state.particleLastTs)/1000,0.001),0.05)
      :0.016;
    state.particleLastTs=ts;
    // Trail fade: erase a slice of alpha each frame instead of repainting,
    // which leaves the fading tails behind the moving heads.
    pctx.globalCompositeOperation='destination-out';
    pctx.fillStyle='rgba(0,0,0,0.085)';
    pctx.fillRect(0,0,rect.width,rect.height);
    pctx.globalCompositeOperation='source-over';
    pctx.lineCap='round';
    for(const p of state.particles){
      const sample=sampleParticleUv(field,p.lat,p.lon);
      p.age+=1;
      if(!sample || p.age>p.life){
        Object.assign(p,spawnParticle(field,rect));
        p.age=0;
        continue;
      }
      // u = eastward m/s, v = northward m/s. WIND_PARTICLE_TIME_SCALE
      // exaggerates real time so 10 m/s wind crosses the field at a
      // readable pace instead of glacial real-time drift.
      const scale=dt*WIND_PARTICLE_TIME_SCALE;
      const dLat=sample.v*scale/111320;
      const dLon=sample.u*scale/(111320*Math.max(0.2,Math.cos(p.lat*Math.PI/180)));
      const p0=project(p.lon,p.lat);
      const nLat=p.lat+dLat,nLon=p.lon+dLon;
      const p1=project(nLon,nLat);
      p.lat=nLat; p.lon=nLon;
      // CL-WG-24: at region zoom a 10 m/s wind moves ~0.02px per frame, so
      // skipping sub-pixel steps blanked the whole canvas. Draw a minimum
      // 0.5px dash along the true heading instead of skipping.
      const pdx=p1.x-p0.x, pdy=p1.y-p0.y;
      const pdist=Math.hypot(pdx,pdy);
      if(pdist===0) continue; // exactly zero wind: no heading, no phantom dot
      let ex=pdx, ey=pdy;
      if(pdist<0.5){
        ex=pdx/pdist*0.5; ey=pdy/pdist*0.5;
      }
      pctx.beginPath();
      pctx.moveTo(p0.x,p0.y);
      pctx.lineTo(p0.x+ex,p0.y+ey);
      pctx.strokeStyle='rgba(2,6,23,.38)';
      pctx.lineWidth=2.6;
      pctx.stroke();
      pctx.beginPath();
      pctx.moveTo(p0.x,p0.y);
      pctx.lineTo(p0.x+ex,p0.y+ey);
      pctx.strokeStyle='rgba(248,250,252,.85)';
      pctx.lineWidth=1.2;
      pctx.stroke();
    }
    state.particleRaf=window.requestAnimationFrame(particleLoop);
  }

  function stopWindParticles(){
    if(state.particleRaf){
      window.cancelAnimationFrame(state.particleRaf);
      state.particleRaf=null;
    }
    state.particleLastTs=null;
    if(state.particleCtx && state.particleCanvas){
      const pctx=state.particleCtx;
      pctx.save();
      pctx.setTransform(1,0,0,1,0,0);
      pctx.clearRect(0,0,state.particleCanvas.width,state.particleCanvas.height);
      pctx.restore();
    }
  }

  function syncWindParticleAnimation(){
    const active=state.windParticles && isWindDirectionLayer() &&
      Boolean(state.particleField || windParticleField());
    if(active){
      ensureParticleCanvas();
      if(!state.particleRaf && !document.hidden){
        state.particleLastTs=null;
        state.particleRaf=window.requestAnimationFrame(particleLoop);
      }
    }else{
      stopWindParticles();
    }
  }

  // Toggle visibility (CL-WG-22 revised): the particle switch exists on
  // wind-direction layers when the active source is the GFS region bundle.
  // u/v lives in the on-demand sidecar, so the switch is shown (disabled,
  // honest loading note) while the sidecar is being fetched; a failed or
  // missing sidecar hides the switch and switches the animation off.
  function syncWindParticleControl(){
    const label=$('wind-particle-toggle-label');
    const note=$('wind-particle-note');
    const toggle=$('wind-particle-toggle');
    if(!label || !toggle) return;
    const dirLayer=isWindDirectionLayer();
    const sidecarCandidate=dirLayer && Boolean(activeGfsDataset());
    let available=sidecarCandidate;
    if(sidecarCandidate && windUvSidecarNeeded()){
      const cached=state.windUvSidecars.get(
        windUvSidecarCacheKey(activeGfsDataset()));
      if(cached==='failed') available=false;
    }
    if(!available) state.windParticles=false;
    label.hidden=!available;
    if(note){
      if(state.windUvSidecarState==='loading' && available && windUvSidecarNeeded()){
        note.textContent=wmT('粒子層 u/v 風場資料載入中…（sidecar 僅在開啟粒子動畫時下載，失敗時誠實退回無粒子層）');
      }else if(!note.dataset.defaultText){
        note.dataset.defaultText=note.textContent;
      }else{
        note.textContent=note.dataset.defaultText;
      }
      note.hidden=!available;
    }
    toggle.disabled=state.windUvSidecarState==='loading';
    toggle.checked=state.windParticles;
    if(state.particleFieldKey!==particleFieldSignature()) state.particleField=null;
    syncWindParticleAnimation();
  }

  const WIND_PARTICLE_TIME_SCALE=700;

  function drawCoverage(){
    const opportunities=activeCoverageOpportunities();
    if(!opportunities.length) return;
    for(const op of opportunities){
      for(const item of op.environment_geometries||[]) drawGeometry(item,op,'environment');
      for(const item of op.subject_geometries||[]) drawGeometry(item,op,'subject');
      for(const camera of op.camera_zones||[]){
        if(!Number.isFinite(Number(camera.lat)) || !Number.isFinite(Number(camera.lon))) continue;
        const p=project(Number(camera.lon),Number(camera.lat));
        ctx.save();
        ctx.beginPath();ctx.arc(p.x,p.y,8,0,Math.PI*2);
        ctx.fillStyle='#fbbf24';ctx.fill();
        ctx.strokeStyle='#111827';ctx.lineWidth=3;ctx.stroke();
        ctx.restore();
      }
    }
  }

  function spotClusterRadius(){
    const compactMap=canvas.clientWidth<=600;
    if(state.mapReady && state.map){
      const zoom=state.map.getZoom();
      if(compactMap){
        if(zoom<6.2) return 44;
        if(zoom<7.5) return 32;
        if(zoom<8.4) return 20;
        return 0;
      }
      if(zoom<6.2) return 24;
      if(zoom<7.5) return 16;
      return 0;
    }
    const span=Math.max(
      state.view.rightlon-state.view.leftlon,
      state.view.toplat-state.view.bottomlat
    );
    if(compactMap){
      if(span>5) return 44;
      if(span>2) return 32;
      if(span>1) return 20;
      return 0;
    }
    if(span>5) return 24;
    if(span>2) return 16;
    return 0;
  }

  function buildSpotHitTargets(){
    const width=canvas.clientWidth,height=canvas.clientHeight;
    const radius=spotClusterRadius();
    const targets=[];
    for(const spot of state.data.spots){
      const p=project(spot.lon,spot.lat);
      if(p.x<0||p.x>width||p.y<0||p.y>height) continue;
      if(spot.spot_id===state.spotId || radius===0){
        targets.push({x:p.x,y:p.y,spots:[spot],radius:spot.spot_id===state.spotId?7:3});
        continue;
      }
      let target=targets.find(t=>
        !t.spots.some(s=>s.spot_id===state.spotId) &&
        Math.hypot(t.x-p.x,t.y-p.y)<radius
      );
      if(!target){
        target={x:p.x,y:p.y,spots:[],radius};
        targets.push(target);
      }
      target.spots.push(spot);
      const points=target.spots.map(s=>project(s.lon,s.lat));
      target.x=points.reduce((sum,q)=>sum+q.x,0)/points.length;
      target.y=points.reduce((sum,q)=>sum+q.y,0)/points.length;
    }
    return targets;
  }

  function zoomToSpotCluster(spots){
    if(!spots?.length) return;
    if(spots.length===1){
      zoomToSpot(spots[0]);
      return;
    }
    let west=Math.min(...spots.map(s=>s.lon)), east=Math.max(...spots.map(s=>s.lon));
    let south=Math.min(...spots.map(s=>s.lat)), north=Math.max(...spots.map(s=>s.lat));
    const lonPad=Math.max(.08,(east-west)*.35), latPad=Math.max(.06,(north-south)*.35);
    setViewBbox({
      leftlon:west-lonPad,rightlon:east+lonPad,
      bottomlat:south-latPad,toplat:north+latPad
    },{animate:true,maxZoom:9});
    renderAll();
  }

  function drawSpots(){
    const selected=selectedSpot();
    const targets=buildSpotHitTargets();
    const compactMap=canvas.clientWidth<=600;
    state.spotHitTargets=targets;
    ctx.save();
    for(const target of targets){
      const spots=target.spots;
      const isSelected=spots.length===1 && spots[0].spot_id===state.spotId;
      if(spots.length>1){
        const r=compactMap
          ? 8+Math.min(4,Math.log2(spots.length+1)*1.6)
          : 9+Math.min(5,Math.log2(spots.length+1)*2);
        ctx.beginPath();ctx.arc(target.x,target.y,r,0,Math.PI*2);
        ctx.fillStyle='rgba(15,23,42,.72)';ctx.fill();
        ctx.strokeStyle='rgba(186,230,253,.72)';ctx.lineWidth=1.5;ctx.stroke();
        ctx.fillStyle='rgba(248,250,252,.9)';
        ctx.font=compactMap?'700 9px -apple-system, sans-serif':'700 10px -apple-system, sans-serif';
        ctx.textAlign='center';ctx.textBaseline='middle';
        ctx.fillText(String(spots.length),target.x,target.y+.5);
        target.radius=r;
      }else{
        ctx.beginPath();
        ctx.arc(target.x,target.y,isSelected?7:2.8,0,Math.PI*2);
        ctx.fillStyle=isSelected?'#fde68a':'rgba(248,250,252,.68)';
        ctx.fill();
        ctx.strokeStyle=isSelected?'rgba(15,23,42,.95)':'rgba(15,23,42,.65)';
        ctx.lineWidth=isSelected?2:1.2;ctx.stroke();
        target.radius=isSelected?7:3;
      }
    }
    ctx.textAlign='start';ctx.textBaseline='alphabetic';
    if(selected){
      const p=project(selected.lon,selected.lat);
      let selectedLabel=selected.name;
      const selectedCfg=layerConfig[state.layer];
      if((selectedCfg?.palette==='cloud'||selectedCfg?.palette==='cloudLow') && !isObservationMode()){
        const value=samplePointValue({lat:selected.lat,lon:selected.lon},state.layer);
        if(Number.isFinite(value)){
          selectedLabel=`${selected.name} · ${selectedCfg.label} ${formatValue(value,state.layer)}`;
        }
      }
      ctx.font=compactMap?'bold 16px -apple-system, sans-serif':'bold 20px -apple-system, sans-serif';
      ctx.fillStyle='#fef3c7';
      ctx.strokeStyle='rgba(2,6,23,.95)';
      ctx.lineWidth=compactMap?4:5;
      const labelWidth=ctx.measureText(selectedLabel).width;
      let labelX=p.x+13;
      if(labelX+labelWidth>canvas.clientWidth-8){
        labelX=Math.max(8,p.x-13-labelWidth);
      }
      const labelY=Math.max(20,p.y-10);
      ctx.strokeText(selectedLabel,labelX,labelY);
      ctx.fillText(selectedLabel,labelX,labelY);
    }
    ctx.restore();
  }

  function nearestCellIndex(lon,lat,data=state.data){
    const lons=data.grid.longitudes, lats=data.grid.latitudes;
    let ci=0,ri=0,cd=Infinity,rd=Infinity;
    lons.forEach((v,i)=>{const d=Math.abs(v-lon);if(d<cd){cd=d;ci=i;}});
    lats.forEach((v,i)=>{const d=Math.abs(v-lat);if(d<rd){rd=d;ri=i;}});
    return ri*data.grid.cols+ci;
  }

  function sampleDatasetNearest(point,data,key,validTime){
    if(!point || !data?.fields?.[key] || !data?.frames?.length) return null;
    const bbox=normalizeViewBbox(data.bbox);
    if(bbox && (
      point.lon<bbox.leftlon || point.lon>bbox.rightlon ||
      point.lat<bbox.bottomlat || point.lat>bbox.toplat
    )) return null;
    const fi=nearestFrameIndex(data,validTime);
    const encoded=data.frames?.[fi]?.values?.[key];
    if(!encoded) return null;
    const index=nearestCellIndex(point.lon,point.lat,data);
    return decodeValue(key,encoded[index],data);
  }

  function classifyFogHazeEnvironment(point){
    if(!point) return null;
    const validTime=frame()?.valid_time_utc || null;
    const visibilityKm=sampleDatasetNearest(point,state.data,'visibility_km',validTime);
    const low=sampleDatasetNearest(point,state.data,'low_cloud_percent',validTime);
    const rh=sampleDatasetNearest(point,state.cwaData,'relative_humidity_2m_percent',validTime);
    const aod=sampleDatasetNearest(point,state.camsData,'aerosol_optical_depth_550nm',validTime);
    const pm25=sampleDatasetNearest(point,state.camsData,'pm2_5_ug_m3',validTime);
    const visibilityLow=Number.isFinite(visibilityKm) && visibilityKm<=5;
    const nearSaturation=Number.isFinite(rh) && rh>=95;
    const lowCloudSupport=Number.isFinite(low) && low>=70;
    const fogSupport=visibilityLow && (nearSaturation || lowCloudSupport);
    const aerosolSupport=(Number.isFinite(pm25) && pm25>=25) || (Number.isFinite(aod) && aod>=.4);
    const aerosolStrong=(Number.isFinite(pm25) && pm25>=35) || (Number.isFinite(aod) && aod>=.8);
    let stateKey='insufficient_visibility_evidence',confidence='low';
    if(fogSupport && aerosolSupport){
      stateKey='mixed_fog_haze';
      confidence=aerosolStrong && nearSaturation?'medium':'low';
    }else if(fogSupport){
      stateKey='fog_supported';
      confidence=nearSaturation && lowCloudSupport?'medium':'low';
    }else if(visibilityLow && aerosolSupport){
      stateKey='haze_supported';
      confidence=aerosolStrong?'medium':'low';
    }else if(visibilityLow){
      stateKey='low_visibility_unresolved';
    }else if(aerosolSupport){
      stateKey='aerosol_present_visibility_not_degraded';
    }else if(Number.isFinite(visibilityKm)){
      stateKey='no_fog_haze_signal';
    }
    return {state:stateKey,confidence,visibilityKm,rh,low,aod,pm25};
  }

  function fogHazeDiagnosticHtml(point){
    const d=classifyFogHazeEnvironment(point);
    if(!d) return '';
    const labels={
      fog_supported:'霧訊號較強',
      haze_supported:'霾／氣膠訊號較強',
      mixed_fog_haze:'霧與霾訊號並存',
      low_visibility_unresolved:'低能見度，原因未定',
      aerosol_present_visibility_not_degraded:'有氣膠訊號，但目前能見度未明顯下降',
      no_fog_haze_signal:'目前無明顯霧／霾訊號',
      insufficient_visibility_evidence:'能見度證據不足'
    };
    const confidence=d.confidence==='medium'?wmT('中信心'):wmT('低信心');
    const metrics=[];
    if(Number.isFinite(d.visibilityKm)) metrics.push(wmT('能見度 {v} km',{v:d.visibilityKm.toFixed(1)}));
    if(Number.isFinite(d.rh)) metrics.push(`RH ${Math.round(d.rh)}%`);
    if(Number.isFinite(d.aod)) metrics.push(`AOD ${d.aod.toFixed(2)}`);
    if(Number.isFinite(d.pm25)) metrics.push(`PM2.5 ${d.pm25.toFixed(1)} µg/m³`);
    return `<div><strong>${wmT('攝影環境診斷')} · ${escapeHtml(labels[d.state]?wmT(labels[d.state]):d.state)}</strong> · ${confidence}</div>`+
      `<div>${escapeHtml(metrics.join(' · ') || wmT('資料不足'))}</div>`+
      '<div class="muted">'+wmT('診斷用：GFS 能見度／低雲 + CWA RH + CAMS AOD／PM2.5；目前不影響攝影評分。')+'</div>';
  }

  function samplingPoint(){
    const op=selectedOpportunity();
    const camera=(op?.camera_zones||[]).find(c=>Number.isFinite(Number(c.lat))&&Number.isFinite(Number(c.lon)));
    if(camera) return {lat:Number(camera.lat),lon:Number(camera.lon),label:'Camera Zone'};
    const spot=selectedSpot();
    return spot ? {lat:spot.lat,lon:spot.lon,label:wmT('景點代表點')} : null;
  }

  function samplePointValue(point,key){
    if(!point) return null;
    const data=activeDataset(key);
    const bbox=normalizeViewBbox(data?.bbox);
    if(bbox && (
      point.lon<bbox.leftlon || point.lon>bbox.rightlon ||
      point.lat<bbox.bottomlat || point.lat>bbox.toplat
    )) return null;
    const values=decodedArray(key);
    if(isObservationMode()){
      return values[nearestCellIndex(point.lon,point.lat,data)] ?? null;
    }

    const lons=data.grid.longitudes, lats=data.grid.latitudes;
    const ascLon=lons[0] < lons[lons.length-1];
    const ascLat=lats[0] < lats[lats.length-1];
    const lonA=ascLon?lons:[...lons].reverse();
    const latA=ascLat?lats:[...lats].reverse();

    function bracket(arr,v){
      if(v<=arr[0]) return [0,0];
      if(v>=arr[arr.length-1]) return [arr.length-1,arr.length-1];
      for(let i=1;i<arr.length;i++) if(v<=arr[i]) return [i-1,i];
      return [arr.length-1,arr.length-1];
    }
    const [x0i,x1i]=bracket(lonA,point.lon), [y0i,y1i]=bracket(latA,point.lat);
    const toOrigX=i=>ascLon?i:lons.length-1-i;
    const toOrigY=i=>ascLat?i:lats.length-1-i;
    const x0=lonA[x0i],x1=lonA[x1i],y0=latA[y0i],y1=latA[y1i];
    const v00=values[toOrigY(y0i)*data.grid.cols+toOrigX(x0i)];
    const v10=values[toOrigY(y0i)*data.grid.cols+toOrigX(x1i)];
    const v01=values[toOrigY(y1i)*data.grid.cols+toOrigX(x0i)];
    const v11=values[toOrigY(y1i)*data.grid.cols+toOrigX(x1i)];
    if([v00,v10,v01,v11].some(v=>v==null)){
      return values[nearestCellIndex(point.lon,point.lat,data)];
    }
    const wx=x1===x0?0:(point.lon-x0)/(x1-x0);
    const wy=y1===y0?0:(point.lat-y0)/(y1-y0);
    if(key==='wind_direction_10m_deg'){
      const speeds=decodedArray('wind_speed_10m_m_s');
      const i00=toOrigY(y0i)*data.grid.cols+toOrigX(x0i);
      const i10=toOrigY(y0i)*data.grid.cols+toOrigX(x1i);
      const i01=toOrigY(y1i)*data.grid.cols+toOrigX(x0i);
      const i11=toOrigY(y1i)*data.grid.cols+toOrigX(x1i);
      return bilinearWindDirection(
        v00,v10,v01,v11,
        speeds[i00],speeds[i10],speeds[i01],speeds[i11],wx,wy
      ) ?? values[nearestCellIndex(point.lon,point.lat,data)];
    }
    return v00*(1-wx)*(1-wy)+v10*wx*(1-wy)+v01*(1-wx)*wy+v11*wx*wy;
  }

  function formatValue(v,key){
    if(v==null || !Number.isFinite(v)) return '—';
    if(key==='observed_cloud_mask') return v>=.5 ? wmT('有雲') : wmT('晴空');
    if(key==='cloud_top_height_m') return `${(v/1000).toFixed(1)} km`;
    if(key.includes('cloud')) return `${Math.round(v)}%`;
    if(key==='visibility_km') return `${v.toFixed(1)} km`;
    if(key==='precip_rate_mm_h') return `${v.toFixed(2)} mm/h`;
    if(key==='wind_speed_10m_m_s') return `${v.toFixed(1)} m/s`;
    if(key==='wind_direction_10m_deg') return `${Math.round(v)}°`;
    if(key==='temperature_2m_c') return `${v.toFixed(1)} °C`;
    if(key==='relative_humidity_2m_percent') return `${Math.round(v)}%`;
    if(key==='precip_total_mm') return `${v.toFixed(1)} mm`;
    if(key==='shortwave_flux_w_m2') return `${Math.round(v)} W/m²`;
    if(key==='aerosol_optical_depth_550nm') return v.toFixed(2);
    if(key==='pm2_5_ug_m3') return v.toFixed(1);
    if(key==='nighttime_lights_radiance_nw_cm2_sr') return `${v.toFixed(v<10?1:0)} nW/(cm²·sr)`;
    return v.toFixed(1);
  }

  function formatTaipeiTime(iso){
    try{
      return new Intl.DateTimeFormat('zh-TW',{
        timeZone:'Asia/Taipei',month:'2-digit',day:'2-digit',
        hour:'2-digit',minute:'2-digit',hour12:false
      }).format(new Date(iso));
    }catch(_){ return iso; }
  }

  function updateControls(){
    const f=frame(), cfg=layerConfig[state.layer];
    const data=activeDataset(state.layer);
    const usingIcon=data===state.iconData;
    const usingCwa=data===state.cwaData;
    const usingJma=data===state.jmaData;
    const usingHimawari=data===state.himawariData;
    const usingCams=data===state.camsData;
    const usingViirs=data===state.viirsData;
    $('time-slider').value=state.frameIndex;
    const forecastHour=Number(f?.forecast_hour || 0);
    const frameLead=`f${String(forecastHour).padStart(3,'0')}`;
    $('time-label').textContent=!f
      ? wmT('此地區尚無可顯示的時間軸')
      : (usingHimawari
      ? wmT('觀測時間 · {t} TST',{t:formatTaipeiTime(f.valid_time_utc)})
      : (usingViirs
        ? wmT('夜間燈光觀測日期 · {d}',{d:f.observation_date || data.provenance?.observation_date || f.valid_time_utc.slice(0,10)})
        : (usingCams
          ? wmT('CAMS 預報時間 · {t} TST',{t:formatTaipeiTime(f.valid_time_utc)})
          : wmT('預報時間 · {t} · +{h}h{ref}',{t:formatTaipeiTime(f.valid_time_utc),h:forecastHour,ref:forecastHour > 48 ? '（參考）' : ''}))));
    $('opacity-label').textContent=`${Math.round(state.weatherOpacity*100)}%`;
    const opacityTitle=$('opacity-title');
    const opacitySlider=$('opacity-slider');
    if(opacityTitle){
      const compactUi=window.matchMedia('(max-width:720px)').matches;
      opacityTitle.textContent=compactUi
        ? wmT(cfg.palette==='cloud'||cfg.palette==='cloudLow'?'雲層透明度':'圖層透明度')
        : wmT(cfg.palette==='cloud'||cfg.palette==='cloudLow'?'雲層顯示強度':'圖層顯示強度');
    }
    if(opacitySlider){
      opacitySlider.title=(cfg.palette==='cloud'||cfg.palette==='cloudLow')
        ? wmT('100% 顯示強度仍保留底圖；雲層最高不透明度限制為 78%')
        : wmT('調整圖層顯示強度');
    }

    const status=$('source-state');
    if(state.source==='demo'){
      status.textContent=wmT('DEMO 範例資料');
      status.className='source-pill demo';
    }else if(state.source==='unavailable'){
      status.textContent=regionStatusText('unavailable');
      status.className='source-pill error';
    }else{
      if(usingHimawari){
        status.textContent='OBS · Himawari-9 2 km';
      }else if(state.modelMode==='auto'){
        status.textContent='AUTO · '+(usingCwa?'CWA WRF 3 km':usingJma?'JMA MSM 5 km':usingIcon?'ICON Global':'GFS 0.25°');
      }else{
        status.textContent='LIVE · '+modelLabel(state.modelMode);
      }
      status.className='source-pill';
    }

    const interpolationLabel=isWindDirectionLayer()
      ? wmT('風向採 u/v 向量循環內插')
      : wmT('顯示雙線性內插');
    let resolution;
    if(usingHimawari){
      const p=data.provenance || {};
      resolution=wmT('原生約 {r} · 瀏覽格 {g}° · 觀測更新約 {m} 分鐘',{r:p.nominal_native_resolution || '2 km at nadir',g:data.grid.step_degrees || 0.02,m:p.nominal_cadence_minutes || 10});
    }else if(usingJma){
      const p=data.provenance || {};
      resolution=wmT('原生約 {r} km · {la}°×{lo}° · 原生時間間隔 {h} h',{r:p.native_resolution_km || 5,la:p.native_lat_step_degrees || 0.05,lo:p.native_lon_step_degrees || 0.0625,h:p.native_time_interval_hours || 1});
    }else if(usingCwa){
      const p=data.provenance || {};
      resolution=wmT('原生約 {r} km · 瀏覽格 {g}° · 公開資料間隔 {h} h',{r:p.native_resolution_km || 3,g:p.browser_grid_spacing_degrees || 0.03,h:p.public_product_interval_hours || 6});
    }else if(usingIcon){
      resolution=`${wmT('原生約 ')}${data.provenance?.native_resolution_km || 13} km · 0.125° remap · ${interpolationLabel}`;
    }else if(usingCams){
      const p=data.provenance || {};
      resolution=wmT('CAMS Global 原生約 {r} km · {h} h · 0.4° 取樣顯示格',{r:p.native_resolution_km || 45,h:p.native_time_interval_hours || 3});
    }else if(usingViirs){
      const p=data.provenance || {};
      resolution=`NASA GIBS · ${p.native_resolution || '500 m'} · ${wmT('每日夜間燈光（原始 DNB）')}`;
    }else{
      resolution=`${wmT('原生 ')}0.25° · ${interpolationLabel}`;
    }
    const cycleText=usingViirs
      ? wmT('觀測日期 {d}',{d:f.observation_date || data.provenance?.observation_date || f.valid_time_utc.slice(0,10)})
      : (usingCams
        ? (data.cycle?.retrieved_at_utc || data.cycle?.label || '—')
        : (data.cycle?.cycle_time_utc || data.cycle?.label || '—'));
    const cycleDisplay=Number.isFinite(Date.parse(cycleText))
      ? `${formatTaipeiTime(cycleText)} TST`
      : cycleText;
    const autoPrefix=state.modelMode==='auto'?wmT('自動模式：依圖層選優先模型 · '):'';
    const compactSummary=$('source-mobile-summary');
    if(usingHimawari){
      const age=observationAgeMinutes(data);
      const ageText=Number.isFinite(age) ? ` · ${wmT('資料年齡 {n} 分',{n:Math.round(age)})}` : '';
      $('cycle-label').textContent=`${wmT('衛星觀測 ')}${formatTaipeiTime(f.valid_time_utc)} TST${ageText} · ${data.grid.rows}×${data.grid.cols} · ${resolution}`;
      if(compactSummary){
        const ageCompact=Number.isFinite(age)?` · ${wmT('{n} 分前',{n:Math.round(age)})}`:'';
        compactSummary.textContent=`${wmT('觀測 ')}${formatTaipeiTime(f.valid_time_utc)} · 2 km${ageCompact}`;
      }
    }else{
      $('cycle-label').textContent=usingViirs
        ? `${wmT('年度合成 ')}${cycleText} · ${data.grid.rows}×${data.grid.cols} · ${resolution}`
        : (usingCams
          ? `${wmT('資料更新 ')}${cycleDisplay} · ${data.grid.rows}×${data.grid.cols} · ${resolution}`
          : `${autoPrefix}${wmT('模型起報 ')}${cycleDisplay} · ${data.grid.rows}×${data.grid.cols} · ${resolution}`);
      if(compactSummary){
        let compactResolution='0.25°';
        let compactCadence='';
        if(usingJma){
          const p=data.provenance || {};
          compactResolution=`${p.native_resolution_km || 5} km`;
          compactCadence=` · ${p.native_time_interval_hours || 1}h`;
        }else if(usingCwa){
          const p=data.provenance || {};
          compactResolution=`${p.native_resolution_km || 3} km`;
          compactCadence=` · ${p.public_product_interval_hours || 6}h`;
        }else if(usingIcon){
          compactResolution=`${wmT('約 ')}${data.provenance?.native_resolution_km || 13} km`;
        }else if(usingCams){
          compactResolution=`${wmT('約 ')}${data.provenance?.native_resolution_km || 45} km`;
          compactCadence=` · ${data.provenance?.native_time_interval_hours || 3}h`;
        }else if(usingViirs){
          compactResolution=data.provenance?.native_resolution || '15 arc-second';
        }
        compactSummary.textContent=usingViirs
          ? `${wmT('年度 ')}${cycleText} · ${compactResolution}`
          : (usingCams
            ? `${wmT('更新 ')}${cycleDisplay.replace(' TST','')} · ${compactResolution}${compactCadence}`
            : `${wmT('起報 ')}${cycleDisplay.replace(' TST','')} · ${compactResolution}${compactCadence}`);
      }
    }
    // CL-UI-106: stash the 模型/起報時間/解析度 facts for the ⓘ dialog
    const wmInfoCycle=usingHimawari
      ? `${wmT('衛星觀測 ')}${formatTaipeiTime(f.valid_time_utc)} TST`
      : (usingViirs?cycleText:cycleDisplay);
    wmDataInfoMeta={model:status.textContent,cycle:wmInfoCycle,resolution};
    wmRenderDataInfoMeta();
    const attributionHost=$('source-attribution');
    if(usingHimawari){
      attributionHost.textContent=wmT('衛星觀測：JMA Himawari-9 / AHI · Distribution: NOAA NODD / AWS Open Data');
    }else if(usingJma){
      attributionHost.innerHTML=wmT('資料模型：JMA MSM · Open Data transport: <a href="https://registry.opendata.aws/open-meteo/" target="_blank" rel="noopener noreferrer">Open-Meteo AWS</a>');
    }else if(usingCams){
      attributionHost.innerHTML=wmT('霧霾資料：Copernicus CAMS Global · API: <a href="https://open-meteo.com/en/docs/air-quality-api" target="_blank" rel="noopener noreferrer">Open-Meteo</a>');
    }else if(usingViirs){
      attributionHost.textContent=wmT('夜間燈光：NASA GIBS VIIRS DNB（NOAA-20）· 每日原始夜間輻亮度；含雲污染、非無雲合成；不等同 Bortle 或天空亮度');
    }else{
      attributionHost.innerHTML='';
    }

    const arr=decodedArray(state.layer).filter(Number.isFinite);
    const min=arr.length?Math.min(...arr):null, max=arr.length?Math.max(...arr):null;
    $('layer-summary').textContent=wmT(cfg.label);
    $('layer-range').textContent=min==null
      ? wmT('畫面資料範圍：—')
      : wmT('畫面資料範圍：{a} – {b}',{a:formatValue(min,state.layer),b:formatValue(max,state.layer)})
        // CL-UI-102 (audit F14): the panel range (actual on-screen data) and
        // the legend's palette domain must never read as two contradicting
        // "ranges" — when they differ, say both from the same sentence.
        +(Number.isFinite(cfg?.domain?.[1]) && Math.abs(cfg.domain[1]-max)>1e-9
          ? ' · '+wmT('圖例色階上限 {a}',{a:formatValue(cfg.domain[1],state.layer)})
          : '');
    let providerRole='GFS';
    if(usingHimawari) providerRole=wmT('Himawari-9 AHI · 觀測');
    else if(usingJma) providerRole='JMA MSM 5 km';
    else if(usingCwa) providerRole='CWA WRF 3 km';
    else if(usingIcon) providerRole=state.modelMode==='auto'?'ICON Global · auto':'ICON Global';
    else if(usingCams) providerRole=state.layer==='pm2_5_ug_m3'?'CAMS Global · PM2.5':'CAMS Global · AOD 550 nm';
    else if(usingViirs) providerRole=wmT('NASA GIBS VIIRS DNB（NOAA-20）· 每日夜間燈光');
    else if(state.modelMode==='auto' && cloudLayers.has(state.layer)) providerRole='GFS fallback';
    const coverageProvider=usingHimawari?'Himawari-9':(usingJma?'JMA MSM 5 km':(usingCwa?'CWA WRF 3 km':(usingIcon?'ICON Global':(usingCams?'CAMS Global':(usingViirs?'NASA GIBS':'GFS 0.25°')))));
    const coverageNote=$('provider-coverage-note');
    if(coverageNote){
      const showCoverageNote=cloudLayers.has(state.layer);
      coverageNote.hidden=!showCoverageNote;
      if(showCoverageNote){
        // CL-UI-102 (audit F17): the note must be model-aware. When the user
        // selected Himawari but the observation bundle has not arrived yet,
        // say so explicitly instead of quoting a stale GFS-only warning.
        if(state.modelMode==='himawari' && !state.himawariData){
          coverageNote.textContent=wmT('Himawari-9 觀測載入中，目前畫面暫以 {p} 呈現。',{p:coverageProvider});
        }else{
          coverageNote.textContent=state.modelMode==='auto'
            ? wmT('空白區＝目前 {p} 無資料，不代表晴朗；切換雲層時自動預報可能改用不同模型。',{p:coverageProvider})
            : wmT('空白區＝目前 {p} 無資料，不代表晴朗。',{p:coverageProvider});
        }
      }
    }
    const unitText=usingHimawari && state.layer==='cloud_top_height_m'
      ? wmT('原始單位 m · 顯示 km')
      : `${wmT('單位 ')}${data.fields[state.layer]?.unit || '—'}`;
    $('layer-unit').textContent=usingHimawari
      ? `${providerRole} · ${unitText} · ${wmT('單張最新觀測')}`
      : (usingViirs
        ? `${providerRole} · ${unitText} · ${wmT('靜態環境背景，不隨氣象預報時間軸變化')}`
        : `${providerRole} · ${unitText} · ${wmT('各模型保留自己的範圍／解析度／時間軸')}`);
    const vertical=data.fields[state.layer]?.vertical_definition || null;
    const verticalHost=$('layer-vertical');
    if(usingHimawari && state.layer==='observed_cloud_mask'){
      verticalHost.innerHTML='<div><strong>Himawari-9 — '+wmT('衛星雲遮罩')+'</strong></div><div>'+wmT('目前衛星觀測：0＝晴空、1＝有雲。這不是預報雲量百分比。')+'</div>';
    }else if(usingHimawari && state.layer==='cloud_top_height_m'){
      verticalHost.innerHTML='<div><strong>Himawari-9 — '+wmT('雲頂高度')+'</strong></div><div>'+wmT('使用 NOAA L2 雲頂高度與視差校正座標定位；缺值常代表晴空或沒有成功雲頂反演。')+'</div><div>'+wmT('雲頂高度不能證明下方沒有其他雲層，也不等同低／中／高雲量百分比。')+'</div>';
    }else if(vertical){
      const modelName=usingJma?'JMA MSM 5 km':(usingCwa?'CWA WRF 3 km':(usingIcon?'ICON Global':'GFS 0.25°'));
      verticalHost.innerHTML=
        `<div><strong>${escapeHtml(modelName)} — ${escapeHtml(cfg.label)}</strong></div>`+
        `<div>${escapeHtml(vertical.native_definition || "—")}</div>`+
        `<div>${escapeHtml(vertical.approx_height || "")}</div>`;
    }else if(
      usingCwa &&
      data.provenance?.cloud_layer_capability?.native_low_mid_high===false
    ){
      verticalHost.innerHTML='<div>'+wmT('CWA M-A0064 目前未提供原生低／中／高雲量；不以相對濕度代理冒充雲量。')+'</div>';
    }else{
      verticalHost.innerHTML='';
    }
    // CL-WG-08: photography-use annotations moved out of the dropdown labels
    // into the「目前圖層」detail panel.
    const photographyNote=PHOTOGRAPHY_LAYER_NOTES[state.layer];
    if(photographyNote){
      const noteDiv=document.createElement('div');
      noteDiv.textContent=wmT(photographyNote);
      verticalHost.appendChild(noteDiv);
    }
    // CL-WG-15: wind-direction layers explain the flow-arrow overlay here
    // (dropdown labels stay clean; the color-wheel legend is unchanged).
    if(isWindDirectionLayer()){
      const arrowNote=document.createElement('div');
      arrowNote.textContent=wmT('箭頭指示氣流吹往方向（疊加於風向色場之上）');
      verticalHost.appendChild(arrowNote);
    }

    syncInspectorVisibility();

    const spot=selectedSpot();
    const point=samplingPoint();
    $('spot-name').textContent=spot?wmSpotName(spot):wmT('尚未選取');
    const sv=samplePointValue(point,state.layer);
    $('spot-value').textContent=point?formatValue(sv,state.layer):'—';
    const sampleMethod=isObservationMode()
      ? wmT('衛星 presentation grid 最近鄰取樣（觀測／反演資料不做雙線性混合）')
      : (usingViirs
        ? wmT('每日夜間燈光為 WMTS 顯示取樣；原始 DNB 含雲污染')
        : wmT('瀏覽器雙線性插值（風向以 u/v 向量循環插值；超出資料範圍不外推）'));
    let viirsQualityHtml='';
    if(usingViirs && point){
      viirsQualityHtml=`<div>${wmT('每日原始 DNB：含雲污染，非無雲合成；無逐格品質旗標')}</div>`;
    }
    // CL-UI-102 (audit F12): on phones the engineering copy (coordinates,
    // sampling method, fog/haze diagnostic) collapses into a single「詳細」
    // accordion instead of three always-visible technical lines. Desktop
    // (>=769px) keeps the existing layout byte-for-byte (1280 zero-change).
    const wmMobileShell=window.matchMedia('(max-width:768px),(max-height:768px)').matches;   // CL-UI-109: min(w,h)≤768
    const environmentHost=$('spot-environment');
    const envHtml=fogHazeDiagnosticHtml(point);
    if(point){
      const detailBody=`<div>${point.lat.toFixed(4)}°, ${point.lon.toFixed(4)}° · ${escapeHtml(point.label)}</div><div>${wmT('取樣：')}${sampleMethod}</div>${viirsQualityHtml}${envHtml?`<div class="environment-diagnostic">${envHtml}</div>`:''}`;
      if(wmMobileShell){
        $('spot-details').innerHTML=`<details class="wm-panel-acc"><summary>${escapeHtml(wmT('詳細'))}</summary><div class="acc-body">${detailBody}</div></details>`;
        if(environmentHost){ environmentHost.hidden=true; environmentHost.innerHTML=''; }
      }else{
        $('spot-details').innerHTML=`<div>${point.lat.toFixed(4)}°, ${point.lon.toFixed(4)}° · ${escapeHtml(point.label)}</div><div>${wmT('取樣：')}${sampleMethod}</div>${viirsQualityHtml}`;
        if(environmentHost){
          environmentHost.hidden=!envHtml;
          environmentHost.innerHTML=envHtml;
        }
      }
    }else{
      $('spot-details').innerHTML='<div>'+wmT('可從下拉選單或地圖上的景點點位選取。')+'</div>';
      if(environmentHost){
        environmentHost.hidden=!envHtml;
        environmentHost.innerHTML=envHtml;
      }
    }

    updateLegend(cfg);
    updateTimeline();
    updateCoverageStatus();
    updateQc();
  }
  // CL-UI-113: the CL-WG-26 50% threshold legend key (and its zoom hint) is
  // retired together with the contour draw it annotated.

  // CL-WG-28: redesigned legend (owner ruling — Windy has no legend and that
  // is a long-running user complaint there, so OUR legend is a differentiator,
  // but it must stay restrained). Compact state = one slim gradient bar +
  // ONLY the first/last value labels; click/tap (or a 500ms long-press on
  // touch) expands the full tick detail. Every gradient/tick below is derived
  // from assets/weather-map-palette.js (LAYER_RENDER_CONFIG / bands /
  // colorFor) — the single source shared with the PNG prerender generator;
  // never hand-copy palette values here. The cursor readout (see
  // updateCursorReadout) remains the PRIMARY value-query channel; the legend
  // is an aid. The legend only renders while the active layer actually has
  // decodable data.
  function updateLegend(cfg){
    const hasData=decodedArray(state.layer).some(Number.isFinite);
    $('legend').hidden=!hasData;
    if(!hasData) return;
    const min=cfg.domain[0], max=cfg.domain[1], mid=(min+max)/2;
    let stopValues=[min,min+(max-min)*.25,mid,min+(max-min)*.75,max];
    let labels=[formatValue(min,state.layer),formatValue(mid,state.layer),formatValue(max,state.layer)];
    if(cfg.palette==='cloudMask'){
      stopValues=[0,1];
      labels=[wmT('晴空'),wmT('有雲')];
    }else if(cfg.palette==='direction'){
      stopValues=[0,90,180,270,360];
      labels=[wmT('北 0°'),wmT('東 90°'),wmT('南 180°'),wmT('西 270°'),wmT('北 360°')];
    }else if(cfg.scale==='precip_rate'){
      stopValues=cfg.ticks;
      labels=['0','1','5','20 mm/h'];
    }else if(cfg.scale==='aod'){
      stopValues=cfg.ticks;
      labels=['0.00','0.20','0.80','1.50+'];
    }else if(cfg.scale==='nightlights'){
      stopValues=cfg.ticks;
      labels=['0','1','5','10','50+'];
    }

    const isCloud=cfg.palette==='cloud'||cfg.palette==='cloudLow';
    let barGradient;
    if(isCloud){
      const bands=cfg.palette==='cloudLow'?LOW_CLOUD_PERCENT_BANDS:CLOUD_PERCENT_BANDS;
      barGradient=`linear-gradient(90deg,${cloudLegendGradient(bands)})`;
    }else{
      barGradient=`linear-gradient(90deg,${stopValues.map(v=>colorFor(v,cfg)).join(',')})`;
    }
    // CL-UI-113: the CL-WG-26 one-line 50% key was retired with the contour
    // draw it annotated; everything else collapse-worthy lives in the panel.
    const expandedLabels=isCloud
      ? `<div class="cloud-legend-labels">${cloudLegendLabels()}</div>`
      : `<div class="legend-row">${labels.map(v=>`<span>${escapeHtml(v)}</span>`).join('')}</div>`;
    const windKey=(state.windVectors || isWindLayer() || isWindDirectionLayer()) ? `
      <div class="wind-key"><span class="wind-arrow-icon">→</span> ${wmT('箭頭＝風去向')}</div>` : '';
    const coverageKey=state.spotId ? `
      <div class="coverage-key">
        <span><i class="coverage-swatch camera"></i>Camera</span>
        <span><i class="coverage-swatch subject"></i>Subject</span>
        <span><i class="coverage-swatch environment"></i>Environment</span>
      </div>` : '';
    $('legend').innerHTML=`
      <div class="legend-title"><strong>${wmT(cfg.label)}</strong><button type="button" class="legend-info" aria-label="${wmT('資料說明')}" title="${wmT('資料說明')}">ⓘ</button></div>
      <button type="button" class="legend-toggle" aria-expanded="${state.legendExpanded?'true':'false'}" aria-label="${wmT('展開／收合完整圖例刻度')}">
        <span class="legend-bar${isCloud?' cloud-percent':''}" style="background:${barGradient}">${isCloud?'<span class="cloud-midline" aria-hidden="true"></span>':''}</span>
        <span class="legend-compact-labels"><span>${escapeHtml(labels[0])}</span><span>${escapeHtml(labels[labels.length-1])}</span></span>
      </button>
      <div class="legend-expanded"${state.legendExpanded?'':' hidden'}>${expandedLabels}
      </div>
      ${windKey}
      ${coverageKey}`;
    const toggle=$('legend').querySelector('.legend-toggle');
    // Click handling lives in attachLegendLongPress (single listener — a
    // duplicate here would double-toggle and cancel every click out).
    attachLegendLongPress(toggle);
  }
  function toggleLegendExpanded(btn){
    state.legendExpanded=!state.legendExpanded;
    btn.setAttribute('aria-expanded',state.legendExpanded?'true':'false');
    const panel=$('legend').querySelector('.legend-expanded');
    if(panel) panel.hidden=!state.legendExpanded;
  }
  // CL-WG-28: touch users get a 500ms long-press instead of a stray tap; the
  // long-press suppresses the click that fires on pointerup so the panel
  // toggles exactly once per gesture.
  function attachLegendLongPress(btn){
    let timer=null;
    let longPressed=false;
    const start=e=>{
      if(e.pointerType==='mouse') return;
      longPressed=false;
      timer=window.setTimeout(()=>{timer=null;longPressed=true;toggleLegendExpanded(btn);},500);
    };
    const cancel=()=>{ if(timer){window.clearTimeout(timer);timer=null;} };
    btn.addEventListener('pointerdown',start);
    btn.addEventListener('pointerup',cancel);
    btn.addEventListener('pointercancel',cancel);
    btn.addEventListener('pointerleave',cancel);
    btn.addEventListener('click',()=>{
      if(longPressed){ longPressed=false; return; }
      toggleLegendExpanded(btn);
    });
  }

  function updateTimeline(){
    const frames=timelineDataset()?.frames || [];
    // Keep the provider-owned timeline contract explicit for existing UI tests.
    const frameLabels=timelineDataset().frames.map(f=>formatTaipeiTime(f.valid_time_utc));
    const last=Math.max(0,frames.length-1);
    const observation=isObservationMode();
    const timeKind=observation?wmT('觀測時間'):wmT('預報時間');
    const tickIndices=[0,Math.round(last*.25),Math.round(last*.5),Math.round(last*.75),last]
      .filter((v,i,a)=>a.indexOf(v)===i);
    $('timeline').innerHTML=tickIndices.map(i=>`<span>${escapeHtml(frameLabels[i] || '')}</span>`).join('');
    $('time-prev').disabled=observation || state.frameIndex<=0;
    $('time-next').disabled=observation || state.frameIndex>=last;
    $('time-prev').setAttribute('aria-label',wmT('前一個')+timeKind);
    $('time-next').setAttribute('aria-label',wmT('下一個')+timeKind);
    $('time-slider').setAttribute('aria-label',timeKind);
    const play=$('time-play');
    play.disabled=observation || frames.length<2;
    play.textContent=state.timelinePlaying?wmT('暫停'):wmT('播放');
    play.setAttribute('aria-pressed',state.timelinePlaying?'true':'false');
    // CL-UI-92: the mockup timeline dock (day pills + hour cells, today/now
    // centered) reads the same provider-owned frame list.
    wmUpdateTimeDock();
  }

  function statusBadge(op){
    if(op.status==='verified' && op.complete) return '<span class="coverage-badge ok">verified</span>';
    if(op.status==='provisional' && op.complete) return '<span class="coverage-badge provisional">provisional</span>';
    return '<span class="coverage-badge pending">needs research</span>';
  }

  function updateCoverageStatus(){
    const host=$('coverage-status');
    if(!state.spotId){
      host.innerHTML='<div>'+wmT('先選景點。題材涵蓋會同時標示 機位／主體／環境。')+'</div>';
      return;
    }

    if(state.coverageSource==='loading'){
      host.innerHTML='<div>'+wmT('Live WeatherGrid 已載入，subject-aware coverage bundle 背景載入中…')+'</div>';
      return;
    }

    if(state.coverageSource==='missing'){
      host.innerHTML='<div class="warn">'+wmT('⚠ Live WeatherGrid 已載入，但尚未發布 subject-aware coverage bundle。請執行 publish_preview。')+'</div>';
      return;
    }

    const group=selectedCoverageGroup();
    if(!group){
      host.innerHTML='<div class="warn">'+wmT('⚠ 此景點尚未進入 B120/B121 coverage migration；目前不能宣稱所有題材的相機與被攝主體均已涵蓋。')+'</div>';
      return;
    }

    const op=selectedOpportunity();
    if(!op){
      const total=Number(group.catalog_opportunity_count ?? group.opportunities.length);
      const migrated=Number(group.coverage_entry_count ?? group.opportunities.length);
      const incomplete=group.opportunities.filter(x=>!x.complete).length;
      const allComplete=Boolean(group.all_topics_complete);
      const union=unionViewport(group.opportunities);
      const providerOk=union ? providerCoversBbox(union) : false;
      // CL-UI-102 (audit F11): no internal-state leakage — the English pipeline
      // badge never leaves the page; an incomplete
      // migration shows no badge at all (the count line below stays honest),
      // and the count wording is product copy, not pipeline jargon.
      const badge=allComplete
        ? `<div><span class="coverage-badge ok">${escapeHtml(wmT('遷移完成 {a} / {b} 個題材',{a:migrated,b:total}))}</span></div>`
        : '';
      host.innerHTML=`
        ${badge}
        <div>${wmT('題材涵蓋 {a} / {b} 個；其中 {c} 個仍在補齊。',{a:migrated,b:total,c:incomplete})}</div>
        <div>${providerOk?wmT('✓ 目前 WeatherGrid bbox 可涵蓋已建立的題材視野。'):wmT('⚠ 目前 WeatherGrid bbox 無法完整涵蓋已建立題材視野。')}</div>
        <div>${wmT('選擇單一題材可檢查 機位／主體／環境。')}</div>`;
      return;
    }

    const providerOk=op.viewport_bbox ? providerCoversBbox(op.viewport_bbox) : false;
    const errors=(op.errors||[]).map(e=>`<div class="warn">⚠ ${escapeHtml(e)}</div>`).join('');
    const warnings=(op.warnings||[]).map(e=>`<div class="warn">△ ${escapeHtml(e)}</div>`).join('');
    host.innerHTML=`
      <div>${statusBadge(op)} <strong>${escapeHtml(op.name_zh||op.opportunity_id)}</strong></div>
      <div>${wmT('機位 {a} · 主體 {b} · 環境 {c}',{a:(op.camera_zones||[]).length,b:(op.subject_geometries||[]).length,c:(op.environment_geometries||[]).length})}</div>
      ${(!op.subject_geometries||op.subject_geometries.length===0)?'<div class="warn">'+wmT('未建立方位資料，僅顯示機位（不以全向環冒充主體扇）。')+'</div>':''}
      <div>${providerOk?wmT('✓ 當前氣象資料涵蓋題材 viewport。'):wmT('⚠ 題材 viewport 超出當前氣象資料範圍；空白區不可視為晴朗。')}</div>
      ${op.note?`<div>${escapeHtml(op.note)}</div>`:''}
      ${errors}${warnings}`;
  }

  function qcMessage(flag){
    const messages={
      visibility_ceiling_dominant:'能見度大量達模型上限，實際遠距能見度可能高於圖示值。',
      constant_field:'此圖層在目前時段幾乎沒有空間差異；可能是合理狀態，仍建議搭配相鄰時段判讀。'
    };
    return wmT(messages[flag] || '此圖層有資料品質提示，請搭配相鄰時段與其他模型判讀。');
  }

  // CL-UI-109 (P2-4): 真實偵測 canvas 狀態 — fail-closed 的時序旗標會在切層
  // 過渡期與畫布矛盾（欄位已繪、徽章仍說「資料層未顯示」）。在欄位繪製完成、
  // 尚未疊上 grid／景點的時間點做 64×64 下採樣 alpha 掃描，複核畫布是否真的
  // 有欄位像素；與旗標聯合判斷（任一為真即視為已繪）。
  function canvasHasFieldPaint(){
    try{
      if(!canvas||!canvas.width||!canvas.height) return false;
      const w=64,h=64;
      const off=document.createElement('canvas');
      off.width=w; off.height=h;
      const octx=off.getContext('2d');
      octx.drawImage(canvas,0,0,w,h);
      const px=octx.getImageData(0,0,w,h).data;
      for(let i=3;i<px.length;i+=4*7){ if(px[i]>0) return true; }
      return false;
    }catch(_){ return false; }
  }

  function setQcSummary(tone,text){
    const summary=$('qc-summary');
    if(!summary) return;
    summary.className=`qc-summary ${tone}`;
    summary.textContent=`${wmT('資料品質')} · ${wmT(text)}`;
  }

  // CL-WG-14 note language is derived from the page's lang attribute (the
  // weather-map page itself is zh-TW; the en/ja strings keep the same
  // semantics for reuse in any language-scoped host).
  const REGIONAL_PRODUCT_NOTE = {
    'zh-TW': '△ 此為區域產品，僅在其涵蓋範圍內繪製，範圍外留白（不代表晴朗）。',
    'en': '△ This is a regional product: it is drawn only within its own coverage; the area outside it stays blank (not clear sky).',
    'ja': '△ これは地域限定プロダクトです。カバー範囲内のみ描画し、範囲外は空白のままです（晴れを意味しません）。'
  };
  function weatherMapNoteLang(){
    const lang=(document.documentElement?.lang||'zh-TW').toLowerCase();
    if(lang.startsWith('en')) return 'en';
    if(lang.startsWith('ja')) return 'ja';
    return 'zh-TW';
  }

  // CL-WG-13/CL-WG-14 honest-degradation label: a regional product on the
  // widened tw display range renders only inside its own coverage; the area
  // outside it is honestly blank (never a fabricated value).
  function regionalModelNoteHtml(){
    const mainData=modelDataset();
    if(mainData===state.data || !mainData?.bbox) return '';
    return '<div class="warn">'+REGIONAL_PRODUCT_NOTE[weatherMapNoteLang()]+'</div>';
  }

  function updateQc(){
    const host=$('qc-status');
    if(state.source==='demo'){
      setQcSummary('warn','DEMO');
      host.innerHTML='<div class="warn">'+wmT('⚠️ 目前顯示 DEMO fixture；發布 live WeatherGrid 後會自動採 ICON cloud / GFS fallback。')+'</div>';
      return;
    }
    const qc=activeQc(state.layer);
    if(!qc){
      setQcSummary('warn','QC 未提供');
      host.innerHTML='<div class="warn">'+wmT('△ QC 資料未提供')+'</div>'+regionalModelNoteHtml();return;
    }
    // CL-WG-18: QC must never claim "✓ 資料正常" when the data layer did not
    // actually render this frame (e.g. basemap timed out, Canvas fallback
    // active, and the field could not be drawn). Show an honest degraded
    // status instead of a green checkmark decoupled from the visible canvas.
    if(!state.lastDataRendered && !state.lastCanvasPainted){
      // CL-UI-102 (audit F15): the QC badge must never contradict what is on
      // the canvas — when the wind-direction arrows DID render but the color
      // field did not, say exactly that instead of a blanket「資料層未顯示」.
      const vectorsDrawn=(state.lastWindVectorCount||0)>0;
      if(vectorsDrawn){
        setQcSummary('warn','風向箭頭已顯示 · 風速色階未顯示');
        host.innerHTML='<div class="warn">⚠ '+escapeHtml(wmT('風向箭頭已顯示（風速色階此時段無可繪資料）'))+'</div>'+regionalModelNoteHtml();
      }else{
        setQcSummary('warn','資料層未顯示');
        const reason=!state.mapReady
          ? wmT('底圖逾時，資料層未顯示')
          : wmT('資料層未顯示（此圖層無可繪資料）');
        host.innerHTML='<div class="warn">⚠ '+escapeHtml(reason)+'</div>'+regionalModelNoteHtml();
      }
      return;
    }
    if(isObservationMode()){
      setQcSummary('ok','觀測正常');
      const distance=qc.nearest_distance_m?.[state.layer];
      const stats=qc.field_stats?.[state.layer];
      const age=observationAgeMinutes();
      const distanceText=distance
        ? wmT('最近鄰對位 p99 {a} km · 最大 {b} km',{a:(distance.p99_m/1000).toFixed(2),b:(distance.max_m/1000).toFixed(2)})
        : wmT('無對位距離 QC');
      const missingText=stats
        ? wmT('有效 {a} / {b} 格',{a:stats.count.toLocaleString(),b:(stats.count+stats.missing).toLocaleString()})
        : '';
      host.innerHTML=
        `<div class="ok">✓ Himawari-9 ${wmT('最新觀測 · {a}',{a:Number.isFinite(age)?Math.round(age)+' '+wmT('分鐘前'):wmT('時間未知')})}</div>`+
        `<div>${escapeHtml(distanceText)}</div>`+
        `<div>${escapeHtml(missingText)}</div>`+
        '<div>'+wmT('雲頂高度缺值可為晴空／無反演，不視為資料錯誤。')+'</div>'+
        regionalModelNoteHtml();
      return;
    }
    const fh=frame().forecast_hour;
    const flags=qc.flags.filter(x=>x.forecast_hour===fh && x.field===state.layer);
    if(!flags.length){
      setQcSummary('ok','資料正常');
      // CL-I18N-12B: the visible status footer was hard-coded zh-TW while the
      // badge above it went through wmT — the two disagreed in en/ja.
      host.innerHTML='<div class="ok">✓ '+escapeHtml(wmT('資料正常'))+'</div>'+regionalModelNoteHtml();
    }else{
      setQcSummary('warn','需注意');
      host.innerHTML=flags.map(x=>`<div class="warn">⚠ ${escapeHtml(qcMessage(x.flag))}<span class="qc-code" title="${escapeHtml(wmT('內部 QC 代碼'))}">${escapeHtml(x.flag)}</span></div>`).join('')+
        regionalModelNoteHtml();
    }
  }

  function renderAll(){
    if(!state.data) return;
    draw();
    updateControls();
    syncWindParticleControl();
    window.__weatherGridCoverageDebug = {
      spotId: state.spotId,
      opportunityId: state.opportunityId,
      coverageSource: state.coverageSource,
      windVectors: state.windVectors,
      windVectorStep: windVectorStep(),
      windVectorCount: state.lastWindVectorCount,
      windParticles: state.windParticles,
      windParticleRunning: Boolean(state.particleRaf),
      windParticleCount: state.particles ? state.particles.length : 0,
      activeModel: activeDataset(state.layer)?.model || null,
      datasets: {
        gfs: state.data,
        cwa: state.cwaData,
        jma: state.jmaData,
        icon: state.iconData,
      },
      displayInterpolation: isObservationMode()?'nearest_observation':'bilinear_subcell',
      iconAvailable: Boolean(state.iconData),
      cwaAvailable: Boolean(state.cwaData),
      jmaAvailable: Boolean(state.jmaData),
      himawariAvailable: Boolean(state.himawariData),
      sourceKind: activeDataset(state.layer)?.source_kind || 'forecast',
      observationTime: state.himawariData?.observation?.time_coverage_end || null,
      modelMode: state.modelMode,
      showCoverageOutline: state.showCoverageOutline,
      timelineModel: timelineDataset()?.model || null,
      pngPrerender: (() => {
        const d = pngFrameDecision(activeDataset(state.layer), state.layer, frame(), state.pngManifest);
        return {ok: d.ok, reason: d.reason || null, file: d.frame?.file || null};
      })(),
      spotPanelVisible: !$('spot-panel').hidden,
      coveragePanelVisible: !$('coverage-panel').hidden,
      view: {...state.view}
    };
    // CL-UI-92: keep the mockup overlay shell (layer chips / side list /
    // mini card / detail modal) in sync with the live state.
    wmRenderOverlays();
  }

  // ===== CL-UI-92: mockup-first weather-map overlay shell (Stage 3b) =====
  // Spec source: origin/task/DESIGN-3 head 3d455f121 —
  // data/v2/audits/design-mockups/mockup-weathermap.html, implemented as
  // overlay components on top of the live WeatherGrid page. Pure visual
  // layer: layer data, timeline logic and API contracts are untouched —
  // the overlays READ the existing state and drive the EXISTING paths only
  // (selectSpot / locateSpot / setFrameIndex). Camera behavior stays
  // CL-UI-59: selecting never moves the camera; re-centering remains the
  // explicit 「📍 定位景點」 action (locateSpot).

  const WM_PHOTO_LAYERS=['low_cloud_percent','visibility_km','wind_speed_10m_m_s','precip_rate_mm_h'];
  const WM_PHOTO_ICONS={'low_cloud_percent':'☁️','visibility_km':'👁️','wind_speed_10m_m_s':'💨','precip_rate_mm_h':'🌧️'};
  let wmMiniSpotId=null;
  let wmOverlayWired=false;
  let wmSideRenderKey=null;
  let wmDockRenderKey=null;
  let wmDockDayIndex={};
  let wmDockTodayKey=null;
  let wmMiniMoveHooked=false;
  let wmDetailSpotId=null;
  let wmDockExpanded=false;   // CL-UI-102 DESIGN-9: mobile band expanded state
  let wmSheetOpen=false;      // CL-UI-102 DESIGN-10: bottom sheet state
  let wmLayerSheetOpen=false; // CL-UI-103: 圖層選單 sheet state（三者互斥）
  let wmSheetRenderKey=null;

  function wmD(){ return WM_STATIC[WM_LANG] || WM_STATIC['zh-TW']; }

  function wmRegionName(){
    const label=window.WeatherMapRegions?.REGION_LABELS?.[state.region];
    return label ? (label[WM_LANG] || label['zh-TW']) : state.region;
  }

  // CL-I18N-12B: the demo fixture (weathergrid_sample.json) names its spots in
  // zh-TW only; the ids are stable, so display names are localized here rather
  // than by rewriting the fixture. Live spots keep their published name.
  const WM_DEMO_SPOT_NAMES={
    'demo-taipei':{en:'Taipei (sample spot)',ja:'台北（サンプル）'},
    'demo-hualien':{en:'Hualien (sample spot)',ja:'花蓮（サンプル）'},
    'demo-taitung':{en:'Taitung (sample spot)',ja:'台東（サンプル）'},
    'demo-penghu':{en:'Penghu (sample spot)',ja:'澎湖（サンプル）'}
  };
  function wmSpotName(spot){
    if(!spot) return '';
    if(WM_LANG==='zh-TW') return spot.name || '';
    const d=WM_DEMO_SPOT_NAMES[spot.spot_id];
    return (d && d[WM_LANG]) || spot.name || '';
  }

  // Honest status badge derived from the live subject-aware coverage bundle
  // (same semantics as updateCoverageStatus); never a fabricated tier.
  function wmSpotCoverage(spotId){
    const group=coverageGroupForSpot(spotId);
    if(!group || !(group.opportunities||[]).length) return {dot:'off',badge:'off',group:null};
    if(group.all_topics_complete) return {dot:'ok',badge:'ok',group};
    return {dot:'soft',badge:'soft',group};
  }

  function wmCovBadgeText(kind){
    const D=wmD();
    return kind==='ok'?D.wm_cov_ok:(kind==='soft'?D.wm_cov_soft:D.wm_cov_off);
  }

  function wmIsOffline(){
    try{ if(navigator.onLine===false) return true; }catch(_){}
    return state.source==='unavailable';
  }

  function wmSampleText(spot,key){
    const value=samplePointValue({lat:spot.lat,lon:spot.lon},key);
    return Number.isFinite(value)?escapeHtml(formatValue(value,key)):'—';
  }

  // ── 圖層切換 ×4（mockup layer-chips；驅動既有 layer-select 同一路徑）──
  // CL-UI-103: 同一份 chips 同時餵兩個 host — 桌面是地圖左上 overlay 列
  // （#layer-chips），390 手機收進圖層 sheet 網格（#wm-ls-chips）；並同步
  // 收合態單 pill 的「目前圖層」標籤。
  function renderWmLayerChips(){
    const hosts=[$('layer-chips'),$('wm-ls-chips')].filter(Boolean);
    if(!hosts.length) return;
    const avail=availableLayerKeys();
    const html=WM_PHOTO_LAYERS.map(key=>{
      const cfg=layerConfig[key];
      const ok=avail.includes(key);
      const cls=`wm-chip${state.layer===key?' on':''}${ok?'':' off'}`;
      const label=`${WM_PHOTO_ICONS[key]} ${escapeHtml(wmT(cfg.label))}`;
      return `<button type="button" class="${cls}" data-wm-layer="${key}"${ok?'':` aria-disabled="true" title="${escapeHtml(wmD().wm_layer_unavailable)}"`}>${label}</button>`;
    }).join('');
    hosts.forEach(host=>{ host.innerHTML=html; });
    const pillLabel=$('layer-sheet-label');
    if(pillLabel){
      const icon=WM_PHOTO_ICONS[state.layer]||'';
      pillLabel.textContent=`${icon} ${wmT(layerConfig[state.layer].label)}`.trim();
    }
  }

  // ── 景點側欄（地區分組＋狀態點＋mono 取樣值）──
  function renderWmSide(){
    const body=$('wm-side-body');
    if(!body) return;
    const spots=state.data?.spots || [];
    const offline=wmIsOffline();
    const key=[state.region,state.spotId,state.layer,spots.length,offline].join('|');
    if(key===wmSideRenderKey) return;
    wmSideRenderKey=key;
    const count=$('wm-side-count');
    if(count) count.textContent=`${spots.length}`;
    const groupTitle=$('wm-side-group');
    if(groupTitle) groupTitle.textContent=`${wmRegionName()} · ${spots.length}`;
    body.innerHTML=spots.map(spot=>{
      const cov=wmSpotCoverage(spot.spot_id);
      const sel=state.spotId===spot.spot_id?' sel':'';
      return `<button type="button" class="wm-spot-row${sel}" data-wm-spot="${escapeHtml(spot.spot_id)}" title="${escapeHtml(wmSpotName(spot))}">`
        +`<span class="wm-dot ${cov.dot}" aria-hidden="true"></span>`
        +`<span class="wm-grow"><span class="wm-s-name">${escapeHtml(wmSpotName(spot))}</span><br><span class="wm-s-sub mono">${escapeHtml(spot.spot_id)}</span></span>`
        +`<span class="wm-s-time mono">${wmSampleText(spot,state.layer)}</span>`
        +`</button>`;
    }).join('');
    const badge=$('wm-offline-badge');
    if(badge){
      if(offline && state.data){
        const stamp=state.data.cycle?.cycle_time_utc || baseFrame()?.valid_time_utc;
        const timeText=Number.isFinite(Date.parse(stamp))?formatTaipeiTime(stamp):'—';
        badge.textContent=wmD().wm_offline_badge.split('{t}').join(timeText);
        badge.hidden=false;
      }else{
        badge.hidden=true;
      }
    }
  }

  // ── 迷你卡（點擊景點原地彈出；mockup .mini 264px 規格）──
  function wmPositionMini(){
    const mini=$('wm-mini');
    if(!mini || mini.hidden) return;
    const spot=(state.data?.spots||[]).find(s=>s.spot_id===wmMiniSpotId);
    if(!spot) return;
    const p=project(spot.lon,spot.lat);
    const wrap=$('map-wrap');
    const w=wrap?wrap.clientWidth:canvas.clientWidth;
    const h=wrap?wrap.clientHeight:canvas.clientHeight;
    // Mockup clamp: keep the 264px card fully inside the map viewport.
    const mx=Math.min(Math.max(8,p.x+18),Math.max(8,w-272));
    const my=Math.min(Math.max(8,p.y-30),Math.max(8,h-248));
    mini.style.left=`${mx}px`;
    mini.style.top=`${my}px`;
  }

  function renderWmMini(){
    const mini=$('wm-mini');
    if(!mini) return;
    const spot=wmMiniSpotId?(state.data?.spots||[]).find(s=>s.spot_id===wmMiniSpotId):null;
    if(!spot || wmMiniSpotId!==state.spotId){
      wmMiniSpotId=null;
      mini.hidden=true;
      return;
    }
    const D=wmD();
    const cov=wmSpotCoverage(spot.spot_id);
    const f=frame();
    const fTime=f?.valid_time_utc?`${formatTaipeiTime(f.valid_time_utc)} TST`:'—';
    mini.innerHTML=`
      <div class="wm-mini-head"><span class="wm-mini-name">${escapeHtml(wmSpotName(spot))}</span>
        <span class="wm-tier ${cov.badge}">${escapeHtml(wmCovBadgeText(cov.badge))}</span>
        <button type="button" class="wm-mini-x" data-wm-act="close" aria-label="${escapeHtml(D.wm_close_btn)}">✕</button></div>
      <div class="wm-mini-region">${escapeHtml(wmRegionName())}</div>
      <div class="wm-mini-win"><span class="wm-dot ${cov.dot}" aria-hidden="true"></span><span class="mono">${fTime} · ${escapeHtml(wmT(layerConfig[state.layer].label))} ${wmSampleText(spot,state.layer)}</span></div>
      <div class="wm-mini-pills">${WM_PHOTO_LAYERS.map(key=>`<span class="wm-pill">${WM_PHOTO_ICONS[key]} <b class="mono">${wmSampleText(spot,key)}</b></span>`).join('')}</div>
      <div class="wm-mini-acts">
        <button type="button" class="wm-btn" data-wm-act="detail">${escapeHtml(D.wm_detail_btn)}</button>
        <a class="wm-btn" href="./reminders.html">${escapeHtml(D.wm_remind_btn)}</a>
        <button type="button" class="wm-btn" data-wm-act="locate">${escapeHtml(D.wm_mini_locate)}</button>
      </div>`;
    mini.hidden=false;
    wmPositionMini();
  }

  function wmOpenMini(spotId){
    if(!spotId) return;
    wmMiniSpotId=spotId;
    renderWmMini();
  }

  function wmCloseMini(){
    wmMiniSpotId=null;
    const mini=$('wm-mini');
    if(mini) mini.hidden=true;
  }

  function wmEnsureMiniMoveHook(){
    if(wmMiniMoveHooked || !state.map || typeof state.map.on!=='function') return;
    wmMiniMoveHooked=true;
    state.map.on('move',()=>{ if(wmMiniSpotId) wmPositionMini(); });
  }

  // ── 詳情彈窗（mockup-3 骨架：真實取樣值＋coverage＋機位摺疊）──
  function wmOpenDetail(spotId){
    const spot=(state.data?.spots||[]).find(s=>s.spot_id===spotId);
    if(!spot) return;
    const D=wmD();
    wmDetailSpotId=spotId;
    const cov=wmSpotCoverage(spotId);
    const nameHost=$('wm-modal-name');
    if(nameHost) nameHost.textContent=wmSpotName(spot);
    const tier=$('wm-modal-tier');
    if(tier){
      tier.className=`wm-tier ${cov.badge}`;
      tier.textContent=wmCovBadgeText(cov.badge);
    }
    // CL-UI-102 (audit F12): coordinates live in the camera-positions
    // accordion (「詳細」摺疊), not on the modal headline.
    const regionHost=$('wm-modal-region');
    if(regionHost) regionHost.textContent=wmRegionName();
    const rows=WM_PHOTO_LAYERS.map(key=>{
      const value=samplePointValue({lat:spot.lat,lon:spot.lon},key);
      const ok=Number.isFinite(value);
      return `<div class="wm-cond-row"><span>${WM_PHOTO_ICONS[key]} ${escapeHtml(wmT(layerConfig[key].label))}</span>`
        +`<span class="mono">${ok?escapeHtml(formatValue(value,key)):'—'}</span>`
        +`<span class="${ok?'wm-cond-ok':'wm-cond-no'}">${ok?'✓':escapeHtml(D.wm_no_data_short)}</span></div>`;
    }).join('');
    const group=cov.group;
    let covHtml;
    if(!group){
      covHtml=`<div>${escapeHtml(D.wm_cov_none)}</div>`;
    }else{
      const migrated=Number(group.coverage_entry_count ?? group.opportunities.length);
      const total=Number(group.catalog_opportunity_count ?? group.opportunities.length);
      const incomplete=group.opportunities.filter(x=>!x.complete).length;
      covHtml=`<div>${escapeHtml(wmT('題材涵蓋 {a} / {b} 個；其中 {c} 個仍在補齊。',{a:migrated,b:total,c:incomplete}))}</div>`;
    }
    const zones=(group?.opportunities||[]).flatMap(op=>op.camera_zones||[]).filter(z=>z&&z.name);
    const zoneList=(Number.isFinite(spot.lat)&&Number.isFinite(spot.lon)
        ? `<div class="mono">${spot.lat.toFixed(4)}°, ${spot.lon.toFixed(4)}°</div>`
        : '')
      + (zones.length
        ? zones.slice(0,6).map(z=>`<div>📍 ${escapeHtml(z.name)}</div>`).join('')
          +(zones.length>6?`<div>… +${zones.length-6}</div>`:'')
        : `<div>${escapeHtml(D.wm_no_camera_zones)}</div>`);
    const body=$('wm-modal-body');
    if(body){
      body.innerHTML=`
        <div class="wm-modal-section">${rows}</div>
        <details class="wm-acc"><summary>${escapeHtml(D.wm_cov_section)}</summary><div class="wm-acc-body">${covHtml}</div></details>
        <details class="wm-acc"><summary>${escapeHtml(D.wm_camera_section)}</summary><div class="wm-acc-body">${zoneList}</div></details>`;
    }
    const overlay=$('wm-detail-overlay');
    if(overlay) overlay.hidden=false;
  }

  function wmCloseDetail(){
    wmDetailSpotId=null;
    const overlay=$('wm-detail-overlay');
    if(overlay) overlay.hidden=true;
  }

  // ── 日期列＋小時軸（today/now 自動置中；只讀既有 frame 契約）──
  function wmUpdateTimeDock(){
    const dock=$('wm-timeline-dock');
    if(!dock) return;
    const tl=timelineDataset();
    const frames=(tl&&tl.frames)||[];
    const show=!isObservationMode() && !isStaticEnvironmentMode() && frames.length>1;
    dock.hidden=!show;
    if(!show){ wmDockRenderKey=null; return; }
    const D=wmD();
    let dayFmt,hmFmt;
    try{
      dayFmt=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'});
      hmFmt=new Intl.DateTimeFormat('zh-TW',{timeZone:'Asia/Taipei',hour:'2-digit',minute:'2-digit',hour12:false});
    }catch(_){ dock.hidden=true; return; }
    let todayKey;
    try{ todayKey=dayFmt.format(new Date()); }catch(_){ todayKey=null; }
    const mmdd=iso=>{
      try{
        const parts=dayFmt.formatToParts(new Date(iso));
        const get=t=>(parts.find(x=>x.type===t)||{}).value||'';
        return `${get('month')}/${get('day')}`;
      }catch(_){ return ''; }
    };
    const relLabel=diffDays=>diffDays===0?` ${D.wm_day_today}`
      :(diffDays===1?` ${D.wm_day_tomorrow}`:(diffDays===2?` ${D.wm_day_after}`:''));
    const dayDiff=key=>Number.isFinite(Date.parse(key))&&todayKey
      ? Math.round((Date.parse(key)-Date.parse(todayKey))/86400000) : null;
    const dayOrder=[];
    const dayMap=new Map();
    frames.forEach((f,i)=>{
      let key;
      try{ key=dayFmt.format(new Date(f.valid_time_utc)); }catch(_){ key=''; }
      if(!dayMap.has(key)){ dayMap.set(key,[]); dayOrder.push(key); }
      dayMap.get(key).push(i);
    });
    wmDockDayIndex=Object.fromEntries(dayOrder.map(k=>[k,dayMap.get(k)]));
    wmDockTodayKey=todayKey;
    const curFrame=frames[state.frameIndex]||frames[0];
    const selDay=curFrame?dayFmt.format(new Date(curFrame.valid_time_utc)):null;
    const nowIdx=nearestFrameIndex(tl,new Date().toISOString());
    const dayRow=$('wm-day-row'), hourRow=$('wm-hour-row');
    if(!dayRow || !hourRow) return;
    dayRow.innerHTML=dayOrder.map(key=>{
      const idxs=dayMap.get(key)||[];
      const label=idxs.length?`${mmdd(frames[idxs[0]].valid_time_utc)}${relLabel(dayDiff(key))}`:key;
      return `<button type="button" class="wm-day-pill${key===selDay?' sel':''}" data-wm-day="${escapeHtml(key)}"><span class="l1">${escapeHtml(label)}</span></button>`;
    }).join('');
    const hourIdx=dayMap.get(selDay)||[];
    hourRow.innerHTML=hourIdx.map(i=>{
      const f=frames[i];
      let hasData=false;
      try{ hasData=datasetHasFrameForLayer(autoDataset(state.layer),state.layer,f.valid_time_utc); }catch(_){}
      const cls=`wm-hour-cell${i===nowIdx?' now':''}${i===state.frameIndex?' sel':''}`;
      return `<button type="button" class="${cls}" data-wm-frame="${i}" title="${escapeHtml(hasData?D.wm_band_ok:D.wm_band_no)}">`
        +`<span class="h mono">${escapeHtml(hmFmt.format(new Date(f.valid_time_utc)))}</span>`
        +`<span class="band ${hasData?'ok':'off'}" aria-hidden="true"></span></button>`;
    }).join('');
    // today / now auto-centering: only on actual selection changes, so the
    // user's manual horizontal browsing is never yanked back mid-drag.
    // CL-UI-102 DESIGN-9: the collapsed-band summary tracks the selection and
    // the expanded state survives re-renders (rows re-built every pass).
    dock.classList.toggle('expanded',Boolean(wmDockExpanded));
    const tlSel=$('wm-tl-sel');
    if(tlSel){
      if(curFrame){
        try{ tlSel.textContent=`${mmdd(curFrame.valid_time_utc)} · ${hmFmt.format(new Date(curFrame.valid_time_utc))}`; }
        catch(_){ tlSel.textContent='—'; }
      }else{ tlSel.textContent='—'; }
    }
    const renderKey=`${state.frameIndex}|${frames.length}|${state.modelMode}|${state.layer}|${dayOrder.length}`;
    if(renderKey===wmDockRenderKey) return;
    wmDockRenderKey=renderKey;
    const selPill=dayRow.querySelector('.sel');
    if(selPill) selPill.scrollIntoView({inline:'center',block:'nearest'});
    const centerCell=hourRow.querySelector('.sel') || hourRow.querySelector('.now');
    if(centerCell) centerCell.scrollIntoView({inline:'center',block:'nearest'});
  }

  // ── 事件接線（delegated，一次註冊）──
  // CL-UI-109 (P3-5): 44px 觸控命中補償 — 控制列/地圖容器 overflow 裁切使
  // 純 CSS ::after 外擴不可靠，改以 capture-phase 命中補償：點擊座標落在
  // 目標視覺矩形外擴至 ≥44px 的範圍內（且未直接命中）時改派目標 click。
  // 視覺零改動；行動殼限定（1280 桌面零改動）。
  let wmHitCompWireDone=false;
  function wmWireHitCompensation(){
    if(wmHitCompWireDone) return;
    wmHitCompWireDone=true;
    const TARGETS=['time-play','reset-view','layer-sheet-btn','data-info-open'];
    document.addEventListener('click',e=>{
      if(!e.isTrusted && !e.__wmProbe) return;   // 只補償真實/探針點擊，程式 el.click() 不重派
      if(!wmIsMobileShell()) return;
      for(const id of TARGETS){
        const el=document.getElementById(id);
        if(!el||el===e.target||(e.target&&el.contains(e.target))) continue;
        const r=el.getBoundingClientRect();
        if(!r.width||!r.height) continue;
        const gx=Math.max(0,44-r.width)/2, gy=Math.max(0,44-r.height)/2;
        if(e.clientX>=r.left-gx&&e.clientX<=r.right+gx&&e.clientY>=r.top-gy&&e.clientY<=r.bottom+gy){
          e.stopImmediatePropagation();
          el.click();
          return;
        }
      }
    },true);
  }

  function wmInitOverlays(){
    if(wmOverlayWired) return;
    wmOverlayWired=true;
    wmWireHitCompensation();   // CL-UI-109 (P3-5): 44px 觸控命中補償（視覺零改動）
    // CL-UI-104: put the timeline dock in its shell home (mobile: fixed ops
    // tray; desktop: floating over the map bottom). Idempotent.
    wmPlaceDockForShell();
    const chips=$('layer-chips');
    if(chips){
      chips.addEventListener('click',e=>{
        const b=e.target.closest('[data-wm-layer]');
        if(!b || b.classList.contains('off')) return;
        state.layer=b.dataset.wmLayer;
        const layerSelect=$('layer-select');
        if(layerSelect) layerSelect.value=state.layer;
        syncWindVectorDefault();
        const windToggle=$('wind-vector-toggle');
        if(windToggle) windToggle.checked=state.windVectors;
        renderAll();
        // CL-UI-109 (P2-4): 換圖層不再 flash inspector — 過渡期間版面狀態一致
      });
    }
    const sideBody=$('wm-side-body');
    if(sideBody){
      sideBody.addEventListener('click',e=>{
        const row=e.target.closest('[data-wm-spot]');
        if(!row) return;
        const spotId=row.dataset.wmSpot;
        const spotSelect=$('spot-select');
        if(spotSelect) spotSelect.value=spotId;
        selectSpot(spotId);
        wmOpenMini(spotId);
      });
    }
    const sideToggle=$('side-toggle');
    if(sideToggle){
      // CL-UI-102 DESIGN-10: the list button opens the full-width bottom
      // sheet (mobile); the old floating .wm-side panel is desktop-only.
      sideToggle.addEventListener('click',()=>wmOpenSheet());
    }
    const layerBtn=$('layer-sheet-btn');
    if(layerBtn){
      // CL-UI-103: 收合態單 pill → 展開圖層 sheet（與列表 sheet 同構）。
      layerBtn.addEventListener('click',()=>wmOpenLayerSheet());
    }
    const tlBar=$('wm-tl-bar');
    if(tlBar){
      // CL-UI-102 DESIGN-9: 點細帶＝展開/收合完整日/時格（固定位置，不拖曳）；
      // 展開時把選中 pill/格捲入可視區（audit F2/F7）。
      // CL-UI-103: 三者互斥 — 展開細帶先收列表 sheet／圖層 sheet。
      tlBar.addEventListener('click',()=>{
        if(wmSheetOpen) wmCloseSheet();
        if(wmLayerSheetOpen) wmCloseLayerSheet();
        wmDockExpanded=!wmDockExpanded;
        tlBar.setAttribute('aria-expanded',wmDockExpanded?'true':'false');
        const dock=$('wm-timeline-dock');
        if(dock) dock.classList.toggle('expanded',wmDockExpanded);
        // CL-UI-105: 細帶展開時操作區改排全寬列（grid 區域重排）
        const opsTray=document.querySelector('.wm-ops');
        if(opsTray) opsTray.classList.toggle('wm-dock-open',wmDockExpanded&&wmIsMobileShell());
        if(wmDockExpanded){
          const selPill=$('wm-day-row')?.querySelector('.sel');
          if(selPill) selPill.scrollIntoView({inline:'center',block:'nearest'});
          const hourRowEl=$('wm-hour-row');
          const selCell=hourRowEl?.querySelector('.sel')||hourRowEl?.querySelector('.now');
          if(selCell) selCell.scrollIntoView({inline:'center',block:'nearest'});
        }
      });
    }
    const sheetHost=$('wm-sheet');
    const layerSheetHost=$('wm-layer-sheet');
    const dimHost=$('wm-map-dim');
    [sheetHost,layerSheetHost,dimHost].forEach(host=>{
      if(!host) return;
      host.addEventListener('click',e=>{
        // CL-UI-103: dim hint / ✕ 收掉「目前開啟的那個」sheet（互斥下只會開一個）。
        // CL-UI-109 (P2-1)：dim hint pill「點此返回」不再綁死列表 sheet —
        // 互斥下僅一個 sheet 開啟，收掉「目前開啟的那個」，圖層 sheet 的
        // 返回 pill 也必須可用（sheet 間互斥但返回鈕各 sheet 獨立可用）。
        if(e.target.closest('[data-wm-act="sheet-close"]')){ if(wmLayerSheetOpen) wmCloseLayerSheet(); else wmCloseSheet(); return; }
        if(e.target.closest('[data-wm-act="layer-sheet-close"]')){ if(wmSheetOpen) wmCloseSheet(); else wmCloseLayerSheet(); return; }
        if(e.target.closest('[data-wm-act="layer-details"]')){
          // 詳細入口：收圖層 sheet 回復地圖全幅，展開 inspector 的圖層詳細並捲到定位。
          // CL-UI-105: 行動版 inspector 預設收合 — 「詳細」＝使用者明確要求，持續展開。
          wmCloseLayerSheet();
          wmInspectorVisible(true,true);
          const detailsToggle=$('layer-details-toggle');
          if(detailsToggle && detailsToggle.getAttribute('aria-expanded')!=='true') detailsToggle.click();
          const lp=$('layer-panel');
          if(lp) lp.scrollIntoView({block:'start'});
          return;
        }
        // CL-UI-103: sheet 內 chips 網格 — 與 #layer-chips 同一路徑；選定即收
        // sheet 回復地圖全幅（DESIGN-10 列選同款節奏）。
        const chip=e.target.closest('[data-wm-layer]');
        if(chip && layerSheetHost.contains(chip)){
          if(chip.classList.contains('off')) return;
          state.layer=chip.dataset.wmLayer;
          const layerSelect=$('layer-select');
          if(layerSelect) layerSelect.value=state.layer;
          syncWindVectorDefault();
          const windToggle=$('wind-vector-toggle');
          if(windToggle) windToggle.checked=state.windVectors;
          wmCloseLayerSheet();
          renderAll();
          // CL-UI-109 (P2-4): 換圖層不再 flash inspector — 過渡期間版面狀態一致
          return;
        }
        const row=e.target.closest('[data-wm-sheet-spot]');
        if(row){
          // 選列＝選景點並自動收 sheet 回復地圖全幅＋迷你卡（DESIGN-10）。
          const spotId=row.dataset.wmSheetSpot;
          wmCloseSheet();
          const spotSelect=$('spot-select');
          if(spotSelect) spotSelect.value=spotId;
          selectSpot(spotId);
          wmOpenMini(spotId);
        }
      });
    });
    const sheetSearch=$('wm-sheet-search');
    if(sheetSearch){
      sheetSearch.addEventListener('input',()=>{ wmSheetRenderKey=null; renderWmSheet(); });
    }
    const grabEl=$('wm-sheet-grab');
    const sheetHead=$('wm-sheet-head');
    const sheetEl=$('wm-sheet');
    let wmSheetDragY=null,wmSheetDragDy=0;
    [grabEl,sheetHead].forEach(el=>{
      if(!el) return;
      el.addEventListener('pointerdown',e=>{
        if(e.target.closest('button,input')) return;
        wmSheetDragY=e.clientY; wmSheetDragDy=0;
        if(sheetEl) sheetEl.style.transition='none';
        try{ el.setPointerCapture(e.pointerId); }catch(_){}
      });
      el.addEventListener('pointermove',e=>{
        if(wmSheetDragY===null||!sheetEl) return;
        wmSheetDragDy=Math.max(0,e.clientY-wmSheetDragY);
        sheetEl.style.transform=`translateY(${wmSheetDragDy}px)`;
      });
      el.addEventListener('pointerup',()=>{
        if(wmSheetDragY===null) return;
        if(sheetEl){ sheetEl.style.transition=''; sheetEl.style.transform=''; }
        if(wmSheetDragDy>80) wmCloseSheet();
        wmSheetDragY=null; wmSheetDragDy=0;
      });
      el.addEventListener('pointercancel',()=>{
        if(sheetEl){ sheetEl.style.transition=''; sheetEl.style.transform=''; }
        wmSheetDragY=null; wmSheetDragDy=0;
      });
    });
    // CL-UI-103: 圖層 sheet 的 grab 下拉收起（同款手勢，收自己的 sheet）。
    const lsGrab=$('wm-layer-sheet-grab');
    const lsHead=$('wm-layer-sheet-head');
    const lsSheet=$('wm-layer-sheet');
    let wmLsDragY=null,wmLsDragDy=0;
    [lsGrab,lsHead].forEach(el=>{
      if(!el) return;
      el.addEventListener('pointerdown',e=>{
        if(e.target.closest('button,input')) return;
        wmLsDragY=e.clientY; wmLsDragDy=0;
        if(lsSheet) lsSheet.style.transition='none';
        try{ el.setPointerCapture(e.pointerId); }catch(_){}
      });
      el.addEventListener('pointermove',e=>{
        if(wmLsDragY===null||!lsSheet) return;
        wmLsDragDy=Math.max(0,e.clientY-wmLsDragY);
        lsSheet.style.transform=`translateY(${wmLsDragDy}px)`;
      });
      el.addEventListener('pointerup',()=>{
        if(wmLsDragY===null) return;
        if(lsSheet){ lsSheet.style.transition=''; lsSheet.style.transform=''; }
        if(wmLsDragDy>80) wmCloseLayerSheet();
        wmLsDragY=null; wmLsDragDy=0;
      });
      el.addEventListener('pointercancel',()=>{
        if(lsSheet){ lsSheet.style.transition=''; lsSheet.style.transform=''; }
        wmLsDragY=null; wmLsDragDy=0;
      });
    });
    const dayRow=$('wm-day-row');
    if(dayRow){
      dayRow.addEventListener('click',e=>{
        const b=e.target.closest('[data-wm-day]');
        if(!b) return;
        const idxs=wmDockDayIndex[b.dataset.wmDay]||[];
        if(!idxs.length) return;
        let target=idxs[0];
        if(b.dataset.wmDay===wmDockTodayKey){
          const nowIso=new Date().toISOString();
          target=idxs.reduce((best,i)=>{
            const d=Math.abs(Date.parse((timelineDataset()?.frames||[])[i]?.valid_time_utc)-Date.parse(nowIso));
            const bd=Math.abs(Date.parse((timelineDataset()?.frames||[])[best]?.valid_time_utc)-Date.parse(nowIso));
            return Number.isFinite(d)&&d<bd?i:best;
          },idxs[0]);
        }
        // CL-UI-102 DESIGN-9: 選定即收合 — picking a day/hour collapses the
        // expanded band again (fixed position, never dragged).
        wmDockExpanded=false;
        stopTimelinePlayback();
        setFrameIndex(target);
      });
    }
    const hourRow=$('wm-hour-row');
    if(hourRow){
      hourRow.addEventListener('click',e=>{
        const b=e.target.closest('[data-wm-frame]');
        if(!b) return;
        wmDockExpanded=false;
        stopTimelinePlayback();
        setFrameIndex(Number(b.dataset.wmFrame));
      });
    }
    const mini=$('wm-mini');
    if(mini){
      mini.addEventListener('click',e=>{
        const act=e.target.closest('[data-wm-act]');
        if(!act) return;
        const kind=act.dataset.wmAct;
        if(kind==='close') wmCloseMini();
        else if(kind==='detail' && wmMiniSpotId) wmOpenDetail(wmMiniSpotId);
        else if(kind==='locate'){
          // Explicit camera action (CL-UI-59) — the only spot path that
          // may re-center the view.
          locateSpot();
          wmCloseMini();
          renderAll();
        }
      });
    }
    const overlay=$('wm-detail-overlay');
    if(overlay){
      overlay.addEventListener('click',e=>{ if(e.target===overlay) wmCloseDetail(); });
      const modal=overlay.querySelector('.wm-modal');
      if(modal){
        modal.addEventListener('click',e=>{
          const act=e.target.closest('[data-wm-act]');
          if(!act) return;
          const kind=act.dataset.wmAct;
          if(kind==='close') wmCloseDetail();
          else if(kind==='locate'){
            locateSpot();
            wmCloseDetail();
            renderAll();
          }
        });
      }
    }
    document.addEventListener('keydown',e=>{
      if(e.key!=='Escape') return;
      wmCloseMini();
      wmCloseDetail();
      if(wmSheetOpen) wmCloseSheet();
      if(wmLayerSheetOpen) wmCloseLayerSheet();
    });
    try{
      window.addEventListener('online',()=>{ wmSideRenderKey=null; renderWmSide(); });
      window.addEventListener('offline',()=>{ wmSideRenderKey=null; renderWmSide(); });
    }catch(_){}
  }

  // ── renderAll 掛鉤：overlay shell 與 live state 同步 ──
  function wmRenderOverlays(){
    wmInitOverlays();
    wmEnsureMiniMoveHook();
    renderWmLayerChips();
    renderWmSide();
    if(wmDetailSpotId && !selectedSpot()) wmCloseDetail();
    renderWmMini();
    // CL-UI-102: bottom sheet re-render (query / frame / layer changes) and
    // cross-page session restore (F18).
    if(wmSheetOpen){
      wmFitSheetPanel();
      renderWmSheet();
    }else{
      wmSheetRenderKey=null;
    }
    // CL-UI-103: 圖層 sheet 開啟中也要貼合首屏高度（resize / 換列時）。
    if(wmLayerSheetOpen){
      wmFitSheetPanel();
    }
    wmRestoreSession();
  }

  // ===== CL-UI-102: DESIGN-9 collapsible timeline + DESIGN-10 bottom sheet ==
  // Spec sources: origin/task/DESIGN-3 head fdae38022 mockup-weathermap.html
  // (DESIGN-9 32px collapsed band / DESIGN-10 full-width bottom sheet) and
  // origin/task/CHALLENGER-16 head 5acec1a57 (mobile 390 audit, 20 findings).
  // Everything below is mobile-only (<=768px): desktop (>=769px) keeps the
  // right side panel and the always-open timeline dock byte-for-byte
  // (1280 regression: zero change). Camera behavior stays CL-UI-59.

  function wmIsMobileShell(){ return window.matchMedia('(max-width:768px),(max-height:768px)').matches; }   // CL-UI-109: min(w,h)≤768（橫向手機也走 APP 版面）

  // Deterministic display heuristic (same spirit as the DESIGN-10 mockup's
  // data-src note): the % is recomputed from the CURRENT layer sample at the
  // CURRENT frame — a display-layer ranking aid, not evaluator output. The
  // row COLOR comes from the same coverage-tier source as the status dot,
  // so one row never carries two contradicting verdicts.
  function wmShootPct(spot){
    // A spot with no subject coverage gets no fabricated ranking value —
    // honest '—' instead of a layer-value heuristic that would clash with
    // the 待研究 tier color in the same row (single-truth ruling).
    const cov=wmSpotCoverage(spot.spot_id);
    if(cov.dot==='off') return null;
    const v=samplePointValue({lat:spot.lat,lon:spot.lon},state.layer);
    if(!Number.isFinite(v)) return null;
    let p=null;
    if(state.layer==='low_cloud_percent') p=100-v;
    else if(state.layer==='visibility_km') p=v/24.1*100;
    else if(state.layer==='wind_speed_10m_m_s') p=100-v*4;
    else if(state.layer==='precip_rate_mm_h') p=100-v*20;
    if(p==null) return null;
    return Math.max(0,Math.min(99,Math.round(p)));
  }

  // CL-UI-104: the dock lives in the fixed operations tray (.wm-ops, before
  // the forecast slider) on the mobile shell in BOTH states — sheet-open
  // re-flows it below the sheet purely in CSS (`.wm-ops` display:contents),
  // so no DOM move is needed while a sheet is open. Desktop keeps the dock
  // floating over the map bottom inside .map-wrap (1280 zero-change).
  function wmPlaceDockForShell(){
    const dock=$('wm-timeline-dock');
    const wrap=document.querySelector('.map-wrap');
    const ops=document.querySelector('.wm-ops');
    if(!dock||!wrap||!ops) return;
    if(wmIsMobileShell()){
      const tn=ops.querySelector('.time-navigator');
      if(tn && dock.parentElement!==ops) ops.insertBefore(dock,tn);
    }else if(dock.parentElement!==wrap){
      wrap.insertBefore(dock,$('wm-mini'));
    }
  }

  // CL-UI-105: 行動版 inspector（目前圖層）預設收合 — 只有兩條展開路徑：
  //   flash: 換圖層時短暫展開（2.6s 後自動收回；sheet 開啟中或使用者已持續展開時不打擾）；
  //   sticky: 圖層 sheet 的「詳細」＝使用者明確要求，持續展開。
  // 桌面 ≥769 永遠清掉行動版收合類別（1280 零改動）。
  let wmInspFlashTimer=null;
  function wmInspectorVisible(show,sticky){
    const insp=document.querySelector('.inspector');
    if(!insp) return;
    if(wmInspFlashTimer){ clearTimeout(wmInspFlashTimer); wmInspFlashTimer=null; }
    if(!wmIsMobileShell()){
      insp.classList.remove('wm-insp-show','wm-insp-sticky');
      return;
    }
    insp.classList.toggle('wm-insp-sticky',Boolean(show&&sticky));
    insp.classList.toggle('wm-insp-show',Boolean(show));
    if(show&&!sticky){
      wmInspFlashTimer=setTimeout(()=>{
        wmInspFlashTimer=null;
        insp.classList.remove('wm-insp-show');
      },2600);
    }
  }
  function wmFlashInspector(){
    if(wmSheetOpen||wmLayerSheetOpen) return;   // sheet 開啟中不被 flash 推擠版面
    const insp=document.querySelector('.inspector');
    if(insp&&insp.classList.contains('wm-insp-sticky')) return; // 已持續展開，維持
    wmInspectorVisible(true,false);
  }

  // DESIGN-10: when the sheet opens the dock (already collapsed to the 32px
  // band) moves from the map overlay into the flow below the sheet — 地圖條 /
  // sheet / 時間帶各佔各列，零互疊；關閉時搬回 map-wrap 原位（桌面永遠不觸發）。
  // CL-UI-104: placement is shell-driven now (wmPlaceDockForShell) — the tray
  // position is the mobile home in both sheet states; the sheet-open re-flow
  // happens in CSS via .wm-ops display:contents.
  function wmRelocateDockForSheet(open){
    wmPlaceDockForShell();
  }

  // stage 高度動態貼合首屏（mockup fitStage 規格：寫死高度會在窄版 header
  // 換行下把底帶推出視窗）。
  // CL-UI-104: the 100dvh fixed shell sizes .map-panel through flex
  // (body 100dvh + overflow hidden), so an explicit pixel height would fight
  // the flex layout — the fit pass now only clears any stale inline height.
  function wmFitSheetPanel(){
    const panel=document.querySelector('.map-panel');
    if(!panel || (!wmSheetOpen && !wmLayerSheetOpen) || !wmIsMobileShell()) return;
    panel.style.height='';
  }

  // CL-UI-109 (P3-6): .wm-ops 的 wm-dock-open 是細帶展開的暫態類別 —
  // 所有收合路徑（關 sheet／收細帶）都同步復位，避免殘留多佔 42px 地圖高度。
  function wmSyncOpsDockOpen(){
    const opsTray=document.querySelector('.wm-ops');
    if(opsTray) opsTray.classList.toggle('wm-dock-open',wmDockExpanded&&wmIsMobileShell());
  }

  function wmOpenSheet(){
    if(wmSheetOpen || !wmIsMobileShell()) return;
    // CL-UI-103: 三者互斥 — 開列表 sheet 先收圖層 sheet。
    if(wmLayerSheetOpen) wmCloseLayerSheet();
    wmSheetOpen=true;
    const panel=document.querySelector('.map-panel');
    const sheet=$('wm-sheet');
    const dim=$('wm-map-dim');
    const btn=$('side-toggle');
    if(panel) panel.classList.add('sheet-open');
    if(sheet){ sheet.classList.add('open'); sheet.setAttribute('aria-hidden','false'); }
    if(dim) dim.hidden=false;
    if(btn) btn.setAttribute('aria-expanded','true');
    wmCloseMini();
    wmDockExpanded=false;
    wmRelocateDockForSheet(true);
    wmFitSheetPanel();
    wmSheetRenderKey=null;
    renderWmSheet();
  }

  function wmCloseSheet(){
    if(!wmSheetOpen) return;
    wmSheetOpen=false;
    const panel=document.querySelector('.map-panel');
    const sheet=$('wm-sheet');
    const dim=$('wm-map-dim');
    const btn=$('side-toggle');
    if(panel){ panel.classList.remove('sheet-open'); panel.style.height=''; }
    if(sheet){ sheet.classList.remove('open'); sheet.setAttribute('aria-hidden','true'); sheet.style.transform=''; }
    if(dim) dim.hidden=true;
    if(btn) btn.setAttribute('aria-expanded','false');
    wmSyncOpsDockOpen();
    wmRelocateDockForSheet(false);
  }

  // ── CL-UI-103: 圖層選單 bottom sheet（與 DESIGN-10 列表 sheet 同構）──
  // 收合態＝地圖左上單 pill（#layer-sheet-btn，標籤跟隨目前圖層）；展開態＝
  // sheet 內 chips 網格＋圖例三行＋「詳細」入口，地圖壓暗收成上緣預覽條
  // （同款）。與時間軸細帶／列表 sheet 三者互斥開啟（開一個收其他）。
  function wmCollapseTimelineBand(){
    if(!wmDockExpanded) return;
    wmDockExpanded=false;
    const dock=$('wm-timeline-dock');
    const tlBar=$('wm-tl-bar');
    if(dock) dock.classList.remove('expanded');
    if(tlBar) tlBar.setAttribute('aria-expanded','false');
    wmSyncOpsDockOpen();
  }

  function wmOpenLayerSheet(){
    if(wmLayerSheetOpen || !wmIsMobileShell()) return;
    // 三者互斥：開圖層 sheet 先收列表 sheet 與時間軸細帶。
    if(wmSheetOpen) wmCloseSheet();
    wmCollapseTimelineBand();
    wmLayerSheetOpen=true;
    const panel=document.querySelector('.map-panel');
    const sheet=$('wm-layer-sheet');
    const dim=$('wm-map-dim');
    const btn=$('layer-sheet-btn');
    if(panel) panel.classList.add('sheet-open');
    if(sheet){ sheet.classList.add('open'); sheet.setAttribute('aria-hidden','false'); }
    if(dim) dim.hidden=false;
    if(btn) btn.setAttribute('aria-expanded','true');
    wmCloseMini();
    wmRelocateDockForSheet(true);
    wmFitSheetPanel();
    renderWmLayerChips();
    // CL-UI-106: 圖層 sheet 模型列 — 頂部模型 chip 退場後的保留入口
    const modelRow=$('wm-ls-model');
    if(modelRow) modelRow.textContent=`${wmT('模型')}：${($('source-state').textContent||'—')}`;
  }

  function wmCloseLayerSheet(){
    if(!wmLayerSheetOpen) return;
    wmLayerSheetOpen=false;
    const panel=document.querySelector('.map-panel');
    const sheet=$('wm-layer-sheet');
    const dim=$('wm-map-dim');
    const btn=$('layer-sheet-btn');
    if(panel){ panel.classList.remove('sheet-open'); panel.style.height=''; }
    if(sheet){ sheet.classList.remove('open'); sheet.setAttribute('aria-hidden','true'); sheet.style.transform=''; }
    if(dim) dim.hidden=true;
    if(btn) btn.setAttribute('aria-expanded','false');
    wmSyncOpsDockOpen();
    wmRelocateDockForSheet(false);
  }

  function renderWmSheet(){
    const sheet=$('wm-sheet');
    const list=$('wm-sheet-list');
    if(!sheet||!list) return;
    const D=wmD();
    const spots=state.data?.spots||[];
    const query=($('wm-sheet-search')?.value||'').trim().toLowerCase();
    const f=frame();
    const hm=Number.isFinite(Date.parse(f?.valid_time_utc||''))?formatTaipeiTime(f.valid_time_utc):'—';
    const key=[state.region,state.frameIndex,state.layer,spots.length,query].join('|');
    if(key===wmSheetRenderKey) return;
    wmSheetRenderKey=key;
    const regionName=wmRegionName();
    const rows=spots.map(spot=>{
      const cov=wmSpotCoverage(spot.spot_id);
      return {spot,cov,pct:wmShootPct(spot)};
    }).filter(r=>!query||`${r.spot.name} ${wmSpotName(r.spot)} ${r.spot.spot_id} ${regionName}`.toLowerCase().includes(query));
    rows.sort((a,b)=>((b.pct??-1)-(a.pct??-1))||String(a.spot.name).localeCompare(String(b.spot.name),'zh-Hant'));
    // 列=狀態點＋名稱＋meta（地區；raw id 不出頁面，audit F12）＋可拍% mono；
    // % 色彩與列首狀態點同一 tier 來源（DESIGN-10 語義契約）。
    list.innerHTML=rows.map(({spot,cov,pct})=>
      `<button type="button" class="wm-sheet-row${state.spotId===spot.spot_id?' sel':''}" data-wm-sheet-spot="${escapeHtml(spot.spot_id)}">`
      +`<span class="wm-dot ${cov.dot}" aria-hidden="true"></span>`
      +`<span class="grow"><span class="r-name">${escapeHtml(wmSpotName(spot))}</span>`
      +`<span class="r-meta">${escapeHtml(regionName)}</span></span>`
      +`<span class="r-pct mono ${cov.dot==='ok'?'wm-p-hi':(cov.dot==='soft'?'wm-p-mid':'wm-p-lo')}">${pct==null?'—':pct+'%'}</span>`
      +`</button>`).join('');
    const count=$('wm-sheet-count');
    if(count) count.textContent=String(D.wm_sheet_n||'{n}').replace('{n}',String(rows.length));
    const sort=$('wm-sheet-sort');
    if(sort) sort.innerHTML=`${escapeHtml(D.wm_sheet_sort)} · <span class="mono">${escapeHtml(hm)}</span>`;
  }

  // ── F18：跨頁往返把 spot/model 一併帶回（region 已有既有機制）──
  const WM_SESSION_KEY='chaselights_wm_session_v1';
  let wmSessionRestored=false;
  let wmSessionTries=0;
  let wmRestoreBusy=false;

  function wmPersistSession(){
    try{
      window.localStorage.setItem(WM_SESSION_KEY,JSON.stringify({
        spot:state.spotId||null,model:state.modelMode,region:state.region
      }));
    }catch(_){ /* best-effort */ }
  }

  function wmRestoreSession(){
    if(wmSessionRestored || wmRestoreBusy) return;
    if(!state.data) return;
    let saved=null;
    try{ saved=JSON.parse(window.localStorage.getItem(WM_SESSION_KEY)||'null'); }catch(_){}
    const dl=state.deepLink||{};
    if(!saved){ wmSessionRestored=true; return; }
    let pendingWork=false;
    // An explicit deep-link spot still wins over the session memory.
    if(!dl.spot && saved.spot && !state.spotId){
      const exists=(state.data.spots||[]).some(s=>s.spot_id===saved.spot);
      if(exists){
        wmRestoreBusy=true;
        try{
          const spotSelect=$('spot-select');
          if(spotSelect) spotSelect.value=saved.spot;
          selectSpot(saved.spot);
        }finally{ wmRestoreBusy=false; }
      }else{
        // PNG-stub first paint carries 0 spots — wait for the full bundle
        // instead of giving up (the stub path would otherwise strand the spot).
        pendingWork=true;
      }
    }
    if(wmSessionRestored || wmRestoreBusy) return;
    if(!dl.spot && saved.model && saved.model!==state.modelMode){
      if(modelDataset(saved.model)){
        wmRestoreBusy=true;
        try{ switchModel(saved.model); }finally{ wmRestoreBusy=false; }
        return;
      }
      pendingWork=true;
    }
    if(pendingWork){
      wmSessionTries+=1;
      if(wmSessionTries>15) wmSessionRestored=true;   // offline/dead model: stop retrying
      return;
    }
    wmSessionRestored=true;
  }

  window.addEventListener('pagehide',()=>{ if(state.data) wmPersistSession(); });

  window.addEventListener('resize',()=>{
    if(state.map) state.map.resize();
    wmPlaceDockForShell();
    wmFitSheetPanel();
    if(!wmIsMobileShell()) wmInspectorVisible(false,false);   // CL-UI-105: 桌面清行動版收合類別
    renderAll();
  });
  load().catch(err=>{
    console.error(err);
    $('source-state').textContent=wmT('載入失敗');
    $('source-state').className='source-pill error';
    setQcSummary('warn',wmT('載入失敗'));
    $('qc-status').innerHTML=`<div class="warn">${escapeHtml(err.message)}</div>`;
  });
})();
