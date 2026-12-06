import {LOCALES,placeId,opportunityId,linkedPlaceId,localized,safeUrl,navigationAction,geometryType,relationValue,runtimeEvaluation,associated,researchTopic,displayLocalizedName} from "./model.mjs";
import {createCatalogState} from "./catalog-state.mjs";
import {browse,validateBrowseIndex} from "./browse-index.mjs";
import {CATALOG_SHA256,BROWSE_INDEX_SHA256} from "./bundle-digests.mjs";
import {createPullToRefresh,fetchCloudDigest} from "./pull-refresh.mjs";
import {fetchMember,MEMBER_TRANSIENT,consumeAuthError,authErrorMessage,AUTH_CONFIG_ENDPOINT,AUTH_LINK_STATUS_ENDPOINT,AUTH_LINK_START_ENDPOINT,parseAuthConfig,parseLinkStatus,consumeLinkResult,linkResultMessage} from "./shell-auth.mjs";
import {createFavoritesClient,localFavorites,persistLocalFavorites,clearLocalFavorites,favoritesFallbackMessage} from "./favorites-client.mjs";
import {loadLocaleSidecar,applyUiCopy,resolveLangFromQuery} from "./locale-loader.mjs";

const copy = {
"zh-TW":{subtitle:"攝影機會研究介面",language:"語言",eyebrow:"獨立 V2 測試入口",headline:"從景點與題材，規劃你的拍攝",intro:"探索已匯入的攝影景點與題材、構圖關係和證據。這不是即時天氣預報。",mode:"研究／展示模式",noData:"尚未提供 V2 正式資料。未顯示任何虛構景點或預報。",hasData:"已載入 V2 研究資料；尚未連接即時判斷。",source:"資料來源",updated:"資料產製時間",loaded:"本機載入時間",none:"未提供",unknown:"未知／未提供",importHeading:"匯入 V2 研究資料",importHelp:"選取 Worker 1／2 的 V2 JSON；不會上傳至伺服器。亦可由同目錄 catalog.v2.json 自動載入。",upload:"選取 JSON",places:"景點",search:"搜尋景點或 ID",empty:"等待 V2 資料",emptyHelp:"匯入包含 places 與 opportunities 的 V2 JSON 後，才會顯示實際研究紀錄。",choose:"選擇左側景點",opportunities:"攝影題材",noneOpp:"此景點沒有已提供的 V2 題材資料。",camera:"Camera Zone · 拍攝位置",subject:"Photo Target · 被攝主體",access:"Navigation / Access · 到達參考",relation:"Camera ↔ Subject · 觀測關係",distance:"距離",azimuth:"方位角",elevation:"仰俯角",time:"季節／時段／天文幾何",timeMissing:"尚未提供可驗證的時段、太陽／月亮／銀河幾何",runtime:"目前沒有可驗證的 V2 即時評估，不提供拍攝適合度或分數。",runtimeReady:"V2 執行結果",advanced:"研究條件、未知項與證據",required:"必要條件",blocker:"直接失敗條件",quality:"品質加分條件",unknowns:"待確認",evidence:"證據來源",notTranslated:"此欄尚未提供此語言的等價敘述",directions:"導航至已驗證到達點",map:"查看暫定座標（非導航）",navPending:"尚無已驗證的到達點；不產生導航路線",footer:"ChaseLights V2 獨立測試介面。研究紀錄不等於指定日期的預報。",invalid:"無法載入 V2 JSON：",count:"個",noMatches:"沒有符合的景點",dataLabel:"V2 研究 JSON",status:"研究狀態",pageTitle:"ChaseLights V2 — 攝影機會研究",skipToContent:"跳至主要內容",languageAria:"語言選擇",provenanceAria:"資料來源與時效",placesAria:"景點清單",opportunitiesAria:"攝影題材與研究資料",refreshing:"重新載入資料…",memberLogin:"登入",memberLoginLine:"使用 LINE 登入",memberLoginGoogle:"使用 Google 登入",memberLoginApple:"使用 Apple 登入",memberLinkToggle:"連結其他登入方式",memberLinkNone:"尚未連結其他登入方式",memberLinkLine:"連結 LINE",memberLinkGoogle:"連結 Google",memberLinkApple:"連結 Apple",memberLinkEmailLabel:"以 Email 驗證連結",memberLinkEmailBtn:"送出",memberLinkEmailSent:"驗證信已寄出，請查收信箱。",memberLinkEmailPending:"Email 驗證連結尚未開放。",memberLinkError:"連結失敗，請重試",memberLabel:"會員"},
en:{subtitle:"Photography opportunity research",language:"Language",eyebrow:"Independent V2 test entry",headline:"Explore places and what to photograph",intro:"Explore imported places, compositions, observation relationships and evidence. This is not a live weather forecast.",mode:"Research / preview mode",noData:"No official V2 dataset is available. No fabricated places or forecasts are shown.",hasData:"V2 research data loaded; live evaluation is not connected.",source:"Data source",updated:"Data generated",loaded:"Loaded locally",none:"Not provided",unknown:"Unknown / not provided",importHeading:"Import V2 research data",importHelp:"Select a Worker 1/2 V2 JSON file; it stays in your browser. An optional catalog.v2.json in this directory is loaded automatically.",upload:"Choose JSON",places:"Places",search:"Search places or IDs",empty:"Waiting for V2 data",emptyHelp:"Import V2 JSON with places and opportunities to display actual research records.",choose:"Select a place on the left",opportunities:"Photography opportunities",noneOpp:"No V2 opportunities were provided for this place.",camera:"Camera Zone · shooting area",subject:"Photo Target · subject",access:"Navigation / Access · arrival reference",relation:"Camera ↔ Subject · observation relation",distance:"Distance",azimuth:"Azimuth",elevation:"Elevation angle",time:"Season / time / celestial geometry",timeMissing:"No verified time, sun, moon or Milky Way geometry supplied",runtime:"No verifiable V2 runtime evaluation; no shooting verdict or score is displayed.",runtimeReady:"V2 runtime result",advanced:"Research conditions, unknowns and evidence",required:"Required",blocker:"Blockers",quality:"Quality factors",unknowns:"Unknowns",evidence:"Evidence sources",notTranslated:"Equivalent text for this language has not been supplied",directions:"Directions to verified arrival point",map:"View provisional coordinate (not directions)",navPending:"No verified arrival point; directions are unavailable",footer:"Independent ChaseLights V2 test interface. Research is not a date-specific forecast.",invalid:"Unable to load V2 JSON: ",count:"",noMatches:"No matching places",dataLabel:"V2 research JSON",status:"Research status",pageTitle:"ChaseLights V2 — Photography research",skipToContent:"Skip to main content",languageAria:"Language selection",provenanceAria:"Data provenance and freshness",placesAria:"Places list",opportunitiesAria:"Photography opportunities and research",refreshing:"Refreshing data…",memberLogin:"Sign in",memberLoginLine:"Sign in with LINE",memberLoginGoogle:"Sign in with Google",memberLoginApple:"Sign in with Apple",memberLinkToggle:"Link other sign-in methods",memberLinkNone:"No linked sign-in methods yet",memberLinkLine:"Link LINE",memberLinkGoogle:"Link Google",memberLinkApple:"Link Apple",memberLinkEmailLabel:"Link via email verification",memberLinkEmailBtn:"Send",memberLinkEmailSent:"A verification email was sent — check your inbox.",memberLinkEmailPending:"Email linking is not open yet.",memberLinkError:"Linking failed, please try again",memberLabel:"Member"},
ja:{subtitle:"撮影機会の調査ビュー",language:"言語",eyebrow:"独立した V2 テスト入口",headline:"撮影地と題材から、撮影を考える",intro:"読み込んだ撮影地、構図、観測関係、根拠を確認できます。リアルタイム天気予報ではありません。",mode:"調査／プレビュー",noData:"正式な V2 データは未提供です。架空の撮影地や予報は表示しません。",hasData:"V2 調査データを読み込みました。リアルタイム判定は未接続です。",source:"データ出典",updated:"データ生成日時",loaded:"ローカル読込日時",none:"未提供",unknown:"不明／未提供",importHeading:"V2 調査データを読み込む",importHelp:"Worker 1／2 の V2 JSON を選択してください。サーバーには送信されません。同じフォルダの catalog.v2.json も自動読込できます。",upload:"JSON を選択",places:"撮影地",search:"撮影地または ID を検索",empty:"V2 データ待機中",emptyHelp:"places と opportunities を含む V2 JSON を読み込むと実際の調査記録を表示します。",choose:"左側から撮影地を選択",opportunities:"撮影機会",noneOpp:"この撮影地の V2 撮影機会は未提供です。",camera:"Camera Zone · 撮影位置",subject:"Photo Target · 被写体",access:"Navigation / Access · 到達地点",relation:"Camera ↔ Subject · 観測関係",distance:"距離",azimuth:"方位角",elevation:"仰俯角",time:"季節／時間帯／天体配置",timeMissing:"検証済みの時間帯・太陽・月・天の川の幾何情報は未提供です",runtime:"検証可能な V2 実行結果はありません。撮影可否や点数は表示しません。",runtimeReady:"V2 実行結果",advanced:"調査条件・不明点・根拠",required:"必須条件",blocker:"阻害条件",quality:"品質向上条件",unknowns:"未確認事項",evidence:"根拠資料",notTranslated:"この言語の同等の説明は未提供です",directions:"確認済み到達地点へナビ",map:"暫定座標を地図表示（ナビではありません）",navPending:"確認済み到達地点がないためナビは利用できません",footer:"ChaseLights V2 独立テスト画面。調査記録は日付指定の予報ではありません。",invalid:"V2 JSON を読み込めません：",count:"件",noMatches:"一致する撮影地はありません",dataLabel:"V2 調査 JSON",status:"調査状態",pageTitle:"ChaseLights V2 — 撮影機会の調査",skipToContent:"メインコンテンツへ移動",languageAria:"言語の選択",provenanceAria:"資料の出典と更新時刻",placesAria:"撮影地一覧",opportunitiesAria:"撮影機会と調査資料",refreshing:"データを再読み込み中…",memberLogin:"ログイン",memberLoginLine:"LINEでログイン",memberLoginGoogle:"Googleでログイン",memberLoginApple:"Appleでログイン",memberLinkToggle:"他のログイン方法を連携",memberLinkNone:"連携済みのログイン方法はありません",memberLinkLine:"LINEを連携",memberLinkGoogle:"Googleを連携",memberLinkApple:"Appleを連携",memberLinkEmailLabel:"メール認証で連携",memberLinkEmailBtn:"送信",memberLinkEmailSent:"確認メールを送信しました。受信箱を確認してください。",memberLinkEmailPending:"メール連携はまだ利用できません。",memberLinkError:"連携に失敗しました。もう一度お試しください",memberLabel:"会員"}
};
const homeCopy = {
"zh-TW":{subtitle:"攝影預報與拍攝題材",eyebrow:"拍攝前，先了解可能性",headline:"攝影預報",intro:"查看拍攝預報，或探索景點與拍攝題材。",evaluationsLink:"攝影條件評估（GUIDANCE 即時參考）",pageTitle:"ChaseLights V2 — 攝影預報",dateStatus:"日期尚未選擇；指定日期預報尚未接線。",forecastStatus:"目前尚無可用的攝影預報",forecastHelp:"你仍可查看現有研究資料，了解拍攝題材與需要留意的條件。",browseResearch:"查看景點與拍攝題材",closeResearch:"關閉研究瀏覽",researchHeading:"景點與拍攝題材",researchScope:"研究資料，非指定日期預報。",toolsHeading:"資料工具",sourceHeading:"資料來源與進階資訊",provenanceAria:"資料來源與進階資訊",loading:"正在載入景點資料…",unavailable:"景點資料尚未提供，請稍後重試。",loadError:"暫時無法載入資料，請重試。",invalidData:"資料結構或語系不完整，無法使用這份資料。請重試或選取其他檔案。",emptyData:"目前尚無可瀏覽的景點資料。",readyData:"景點研究資料已載入。",retry:"重試載入",reload:"重新載入景點資料",clearSearch:"清除搜尋",placeNameMissing:"景點名稱尚未提供",placeIdentity:"景點識別碼",advanced:"資料來源與進階資訊",importHeading:"匯入研究資料",importHelp:"選取 V2 研究 JSON；資料留在此瀏覽器，不會上傳。匯入資料不會啟用攝影預報。",framingHint:"請先確認現場通行與安全，再於確認開放的範圍自行取景；研究範圍不是指定機位。",favStarAdd:"加入我的最愛",favStarRemove:"移除我的最愛",favNotice:"收藏暫時無法同步，已保存在此裝置。"},
en:{subtitle:"Photography forecasts and subjects",eyebrow:"Explore possibilities before your shoot",headline:"Photography forecast",intro:"Check photography forecasts or explore places and subjects to photograph.",evaluationsLink:"Photography condition evaluation (live GUIDANCE)",pageTitle:"ChaseLights V2 — Photography forecast",dateStatus:"No date selected; date-specific forecasts are not connected yet.",forecastStatus:"No photography forecast is available yet.",forecastHelp:"You can still browse existing research to understand subjects and the conditions to consider.",browseResearch:"Explore places and photography subjects",closeResearch:"Close research browser",researchHeading:"Places and photography subjects",researchScope:"Research information, not a date-specific forecast.",toolsHeading:"Data tools",sourceHeading:"Data sources and advanced information",provenanceAria:"Data sources and advanced information",loading:"Loading place information…",unavailable:"Place information is not available yet. Please retry later.",loadError:"Information could not be loaded. Please try again.",invalidData:"Invalid structure or incomplete localization. This information cannot be used. Retry or choose another file.",emptyData:"There is no place information to browse yet.",readyData:"Place research information loaded.",retry:"Retry loading",reload:"Reload place information",clearSearch:"Clear search",placeNameMissing:"Place name not provided",placeIdentity:"Place identifier",advanced:"Data sources and advanced information",importHeading:"Import research information",importHelp:"Choose a V2 research JSON file. It stays in this browser and is not uploaded. Importing does not enable photography forecasts.",framingHint:"Check local access and safety first, then choose your composition within confirmed open areas. A researched area is not a prescribed tripod position.",favStarAdd:"Add to favorites",favStarRemove:"Remove from favorites",favNotice:"Favorites could not be synced; saved on this device."},
ja:{subtitle:"撮影予報と撮影の題材",eyebrow:"撮影の前に、可能性を確認",headline:"撮影予報",intro:"撮影予報を確認したり、撮影地と題材を調べたりできます。",evaluationsLink:"撮影条件評価（ライブGUIDANCE）",pageTitle:"ChaseLights V2 — 撮影予報",dateStatus:"日付は未選択です。指定日の予報はまだ接続されていません。",forecastStatus:"撮影条件の予報はまだ利用できません。",forecastHelp:"既存の調査情報から、撮影の題材と確認すべき条件を調べられます。",browseResearch:"撮影地と撮影の題材を見る",closeResearch:"調査情報を閉じる",researchHeading:"撮影地と撮影の題材",researchScope:"調査情報であり、指定日の予報ではありません。",toolsHeading:"データツール",sourceHeading:"データの出典と詳細情報",provenanceAria:"データの出典と詳細情報",loading:"撮影地の情報を読み込んでいます…",unavailable:"撮影地の情報はまだ提供されていません。後でもう一度お試しください。",loadError:"情報を読み込めませんでした。もう一度お試しください。",invalidData:"構造または翻訳が不完全なため、この情報は使用できません。再試行するか、別のファイルを選択してください。",emptyData:"閲覧できる撮影地の情報はまだありません。",readyData:"撮影地の調査情報を読み込みました。",retry:"読み込みを再試行",reload:"撮影地の情報を再読み込み",clearSearch:"検索をクリア",placeNameMissing:"撮影地の名称は未提供です",placeIdentity:"撮影地の識別子",advanced:"データの出典と詳細情報",importHeading:"調査情報を読み込む",importHelp:"V2 調査 JSON を選択してください。情報はこのブラウザー内に留まり、アップロードされません。読み込んでも撮影予報は有効になりません。",framingHint:"まず現地の通行条件と安全を確認し、開放が確認できた範囲で構図を選んでください。調査上の範囲は指定の三脚位置ではありません。",favStarAdd:"お気に入りに追加",favStarRemove:"お気に入りから削除",favNotice:"お気に入りを同期できませんでした。この端末に保存しました。"}
};
for (const locale of LOCALES) Object.assign(copy[locale], homeCopy[locale]);
const browseCopy={
"zh-TW":{openFilters:"搜尋與題材篩選",closeFilters:"關閉篩選",topicHeading:"攝影題材（多選，符合任一項）",clearFilters:"清除全部篩選",resultCount:"符合景點",researchOnly:"僅供研究 · 尚無攝影預報",unknownMetadata:"行政區與當地時區尚未核實",indexInvalid:"研究索引無法驗證；請勿將資料視為攝影預報。",unclassified:"題材分類尚未提供",indexCommit:"研究索引 commit SHA",canonicalPin:"Canonical 來源 commit／Git Blob",sortStatus:"依景點名稱排序；行政區、分數與距離排序尚無可信資料"},
en:{openFilters:"Search and topic filters",closeFilters:"Close filters",topicHeading:"Photography topics (match any selected)",clearFilters:"Clear all filters",resultCount:"Matching places",researchOnly:"Research only · No photography forecast",unknownMetadata:"Region and local time zone are unverified",indexInvalid:"Research index could not be verified; no photography forecast is available.",unclassified:"Topic classification unavailable",indexCommit:"Research index commit SHA",canonicalPin:"Canonical source commit / Git blob",sortStatus:"Sorted by place name; verified region, score and distance sorting unavailable"},
ja:{openFilters:"検索と題材フィルター",closeFilters:"フィルターを閉じる",topicHeading:"撮影題材（複数選択、いずれかに一致）",clearFilters:"すべての条件を解除",resultCount:"一致する撮影地",researchOnly:"調査資料のみ · 撮影予報は未提供",unknownMetadata:"行政区分と現地の時間帯は未確認",indexInvalid:"調査索引を検証できません。撮影予報として利用できません。",unclassified:"題材の分類は未提供",indexCommit:"調査索引の commit SHA",canonicalPin:"Canonical 出典 commit／Git Blob",sortStatus:"撮影地名順。確認済みの行政区分・点数・距離による並べ替えは未提供"}
};
for(const locale of LOCALES)Object.assign(copy[locale],browseCopy[locale]);
const topicCopy={
"zh-TW":{
  topicsHere:"這裡可以拍什麼",topicGuide:"拍攝特色",topicTargets:"畫面中的主體",
  topicScope:"這些題材仍為待審核的研究資料，並非已核准的正式拍攝指南。",
  topicConditions:"特殊拍攝條件",topicConditionsHelp:"以下是題材的研究條件，並非目前已符合的結果。",evalLiveCond:"條件",evalLiveVerdict:"判定",evalPass:"符合",evalFail:"未符",evalLiveTitle:"即時條件狀態（GUIDANCE 參考，非保證）",evalLiveValue:"現值",evalLiveThreshold:"門檻",evalLiveNext:"下一個符合時段",evalLiveLink:"開啟攝影條件評估",evalLiveNone:"目前無此機會的即時評估資料",evalNow:"現在",evalInWin:"窗內",evalOutWin:"窗外",evalDeclared:"宣告成立",
  required:"拍攝所需的條件",requiredHelp:"這些條件會影響題材能否成立，目前尚未判定是否符合。",
  quality:"可能提升拍攝效果的條件",qualityHelp:"這些因素可能改善照片，不代表已符合，也不會產生攝影分數。",
  blocker:"可能妨礙拍攝的條件",blockerHelp:"若這些情況出現，可能不適合拍攝；此處沒有判定它們已發生。",
  otherConditions:"其他研究條件",guidanceMode:"拍攝參考",verifyMode:"需另行確認",autoMode:"自動判斷尚未接線",modeMissing:"判斷方式尚未提供",
  weatherDomain:"天氣",astronomyDomain:"天文與光線",seasonDomain:"季節與時段",compositionDomain:"構圖",
  subjectDomain:"主體狀態",spaceDomain:"太空天氣",oceanDomain:"海象",waterDomain:"水況",otherDomain:"其他條件",
  descriptionMissing:"這個題材的簡介尚未提供。",targetsMissing:"尚未提供更詳細的被攝主體資訊。",
  conditionsMissing:"尚未提供特殊拍攝條件；不代表沒有條件限制。",
  assessmentHeading:"條件判斷與未來即時評估",automationUnavailable:"此題材尚未支援可信的自動條件判斷。"
},
en:{
  topicsHere:"What can you photograph here?",topicGuide:"Photographic character",topicTargets:"Subjects in the frame",
  topicScope:"These subjects are research awaiting review, not an approved photography guide.",
  topicConditions:"Special shooting conditions",topicConditionsHelp:"These are researched conditions for the subject, not results showing they are met now.",evalLiveCond:"Condition",evalLiveVerdict:"Status",evalPass:"Met",evalFail:"Not met",evalLiveTitle:"Live condition status (GUIDANCE only, not a guarantee)",evalLiveValue:"Value",evalLiveThreshold:"Threshold",evalLiveNext:"Next qualifying window",evalLiveLink:"Open the condition evaluation page",evalLiveNone:"No live evaluation data for this opportunity yet",evalNow:"Now",evalInWin:"in window",evalOutWin:"out of window",evalDeclared:"declared",
  required:"Conditions needed for the subject",requiredHelp:"These conditions affect whether the subject can be photographed. They have not been assessed here.",
  quality:"Conditions that may improve the photograph",qualityHelp:"These factors may improve the photograph. They are not confirmed and do not produce a photography score.",
  blocker:"Conditions that may prevent the photograph",blockerHelp:"If present, these conditions may make the photograph unsuitable. Their presence has not been assessed here.",
  otherConditions:"Other researched conditions",guidanceMode:"Shooting reference",verifyMode:"Needs verification",autoMode:"Automatic evaluation not connected",modeMissing:"Evaluation method not provided",
  weatherDomain:"Weather",astronomyDomain:"Astronomy and light",seasonDomain:"Season and timing",compositionDomain:"Composition",
  subjectDomain:"Subject state",spaceDomain:"Space weather",oceanDomain:"Sea conditions",waterDomain:"Water conditions",otherDomain:"Other conditions",
  descriptionMissing:"A description of this subject has not been provided.",targetsMissing:"Further details of the photographic subject have not been provided.",
  conditionsMissing:"Special shooting conditions have not been provided. This does not mean there are no constraints.",
  assessmentHeading:"Condition assessment and future live evaluation",automationUnavailable:"Trusted automatic condition assessment is not supported for this subject yet."
},
ja:{
  topicsHere:"ここでは何を撮れる？",topicGuide:"撮影の特徴",topicTargets:"画面に収める被写体",
  topicScope:"これらの題材は審査待ちの調査情報であり、承認済みの撮影ガイドではありません。",
  topicConditions:"撮影に関わる特別な条件",topicConditionsHelp:"題材について調査された条件です。現在、条件を満たしているという判定ではありません。",evalLiveCond:"条件",evalLiveVerdict:"判定",evalPass:"適合",evalFail:"不適合",evalLiveTitle:"ライブ条件状態（GUIDANCE参考・保証なし）",evalLiveValue:"現在値",evalLiveThreshold:"閾値",evalLiveNext:"次の適合時間帯",evalLiveLink:"撮影条件評価を開く",evalLiveNone:"この機会のライブ評価データはまだありません",evalNow:"現在",evalInWin:"窓内",evalOutWin:"窓外",evalDeclared:"申告済み",
  required:"撮影に必要な条件",requiredHelp:"題材を撮影できるかに関わる条件です。ここでは現在の成否を判定していません。",
  quality:"写真の仕上がりを高める条件",qualityHelp:"写真の表現を高める可能性がある要素です。確認済みという意味ではなく、撮影スコアも算出しません。",
  blocker:"撮影を妨げる可能性がある条件",blockerHelp:"該当すると撮影に適さない場合があります。現在発生していると判定したものではありません。",
  otherConditions:"その他の調査条件",guidanceMode:"撮影の参考",verifyMode:"別途確認が必要",autoMode:"自動判定は未接続",modeMissing:"判定方法は未提供",
  weatherDomain:"天気",astronomyDomain:"天文と光",seasonDomain:"季節と時間帯",compositionDomain:"構図",
  subjectDomain:"被写体の状態",spaceDomain:"宇宙天気",oceanDomain:"海況",waterDomain:"水の状態",otherDomain:"その他の条件",
  descriptionMissing:"この題材の説明はまだ提供されていません。",targetsMissing:"被写体の詳しい情報はまだ提供されていません。",
  conditionsMissing:"特別な撮影条件は未提供です。制約がないことを意味しません。",
  assessmentHeading:"条件の判定と今後のリアルタイム評価",automationUnavailable:"この題材の信頼できる自動条件判定はまだ利用できません。"
}};
for(const locale of LOCALES)Object.assign(copy[locale],topicCopy[locale]);
const researchCopy={
"zh-TW":{sourceCommit:"來源 commit SHA（資料聲明）",catalog:"研究來源",imported:"研究匯入時間（不是預報有效時間）",readiness:"研究成熟度",revision:"來源版本",review:"審核狀態",schema:"資料格式版本不相容",invalid:"資料結構或語系不完整",noData:"沒有可匯入的 V2.1 題材",accessNotes:"拍攝區域與安全資訊",missingEvidence:"來源索引尚未提供公開連結",framingHint:"攝影師可在開放且安全的範圍自行選擇構圖；研究中的拍攝範圍不是指定機位。",conditionsMain:"需要留意的環境與天文條件（非即時判定）",risksMain:"已知限制與風險",unknownMain:"尚待核實",evidenceMain:"研究證據索引",evidenceItems:"筆",seeDetails:"請展開查核來源",technicalGeometry:"拍攝範圍、被攝主體及觀測幾何（研究參考）",riskNotProvided:"尚無可核實的安全資訊，請現場查核"},
en:{sourceCommit:"Source commit SHA (declared by data)",catalog:"Research source",imported:"Research imported (not forecast valid time)",readiness:"Research readiness",revision:"Source revision",review:"Review status",schema:"Unsupported schema version",invalid:"Invalid structure or incomplete localization",noData:"No V2.1 opportunities to import",accessNotes:"Camera access and safety",missingEvidence:"Evidence index has no public URL",framingHint:"Choose your own composition within open, safe areas; a researched camera area is not a prescribed tripod position.",conditionsMain:"Weather and astronomy requirements (not a live assessment)",risksMain:"Known restrictions and risks",unknownMain:"Still unverified",evidenceMain:"Research evidence references",evidenceItems:"entries",seeDetails:"Expand to inspect sources",technicalGeometry:"Camera area, subject and observation geometry (research reference)",riskNotProvided:"Verified safety information is unavailable; check local access"},
ja:{sourceCommit:"出典 commit SHA（データの申告）",catalog:"調査資料の出典",imported:"調査取込日時（予報有効時刻ではありません）",readiness:"調査の進捗",revision:"出典リビジョン",review:"審査状況",schema:"非対応のスキーマバージョン",invalid:"構造または翻訳が不完全",noData:"読み込める V2.1 撮影機会がありません",accessNotes:"撮影区域・安全情報",missingEvidence:"証拠索引に公開URLがありません",framingHint:"開放され安全な範囲で構図は撮影者が選べます。調査上の撮影範囲は指定された三脚位置ではありません。",conditionsMain:"気象・天文上の条件（現在の判定ではありません）",risksMain:"既知の制限と危険",unknownMain:"未確認事項",evidenceMain:"調査根拠の参照",evidenceItems:"件",seeDetails:"展開して出典を確認",technicalGeometry:"撮影範囲・被写体・観測幾何（調査上の参考）",riskNotProvided:"確認済みの安全情報はありません。現地の立入条件を確認してください"}
};
if (LOCALES.some(l => Object.keys(copy[l]).sort().join("|") !== Object.keys(copy["zh-TW"]).sort().join("|") || Object.keys(researchCopy[l]).sort().join("|") !== Object.keys(researchCopy["zh-TW"]).sort().join("|"))) throw new Error("Incomplete locale UI dictionary");
const $ = id => document.getElementById(id);
const node = (tag, className, text) => {const e=document.createElement(tag);if(className)e.className=className;if(text!==undefined)e.textContent=String(text);return e;};
const state={locale:"zh-TW",catalog:null,selected:null,source:null,loaded:null,status:"loading",member:null,cloudDigest:null,favNotice:false};
let researchIndex=null,indexInvalid=false;
const selectedTopics=new Set();
// CL-UI-55: cloud-backed favorites (/api/v1/favorites). The member session
// cookie takes precedence server-side; anonymous users carry a device id.
// The local chaselights_favs_v2 list (shared with the V1 shell) is the
// offline fallback and is uploaded/merged on first launch and after login.
const favoritesClient=createFavoritesClient({onNotice:()=>{state.favNotice=true;render();}});
let favoriteIds=new Set(localFavorites());
function persistFavorites(){persistLocalFavorites([...favoriteIds]);}
async function refreshFavorites(){
  try{
    const ids=await favoritesClient.syncLocal();
    if(Array.isArray(ids)){
      // CL-UI-57: the broadcast cloud set REPLACES the local set — merge-only
      // semantics could never remove a previous member's favorites after
      // logout (the anonymous device list is the signed-out truth).
      favoriteIds=new Set(ids);
      persistFavorites();
      state.favNotice=false;
    }
  }catch{state.favNotice=true;}
  render();
}
function syncStarButtons(){
  for(const b of document.querySelectorAll("#detail .fav-star")){
    const on=favoriteIds.has(b.getAttribute("data-fav-place"));
    b.textContent=on?"★":"☆";
    b.setAttribute("aria-pressed",String(on));
    const label=t(on?"favStarRemove":"favStarAdd");
    b.setAttribute("aria-label",label);b.title=label;
  }
}
async function sha256(raw){const bytes=new TextEncoder().encode(raw);return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('');}
const catalogState=createCatalogState({onChange:data=>{Object.assign(state,data);if(data.status==='ready'&&!data.verifiedBundle)selectedTopics.clear();render();},
  verifyDefault:async raw=>(await sha256(raw))===CATALOG_SHA256});
try {const saved=localStorage.getItem("chaselights-v2-locale");if(LOCALES.includes(saved))state.locale=saved;}catch{}
const queryLang=resolveLangFromQuery(location.search);if(LOCALES.includes(queryLang))state.locale=queryLang;
$("language").value=state.locale;
$("language").addEventListener("change",e=>{state.locale=e.target.value;try{localStorage.setItem("chaselights-v2-locale",state.locale);}catch{}render();const lang=state.locale;void loadLocaleFor(lang).then(ok=>{if(ok&&state.locale===lang)render();});});
$("search").addEventListener("input",()=>{renderPlaces();renderDetail();});
$("clear-search").addEventListener("click",()=>{$("search").value="";renderPlaces();renderDetail();$("search").focus();});
$("clear-filters").addEventListener("click",()=>{$("search").value="";selectedTopics.clear();render();});
function filterPanel(open){$("filter-panel").hidden=!open;$("open-filters").setAttribute("aria-expanded",String(open));if(open)$("search").focus();else $("open-filters").focus();}
$("open-filters").addEventListener("click",()=>filterPanel(true));
$("close-filters").addEventListener("click",()=>filterPanel(false));
const mobile=matchMedia('(max-width:700px)');
function updateFilterPanel(){if(!mobile.matches){$("filter-panel").hidden=false;$("open-filters").setAttribute("aria-expanded","true");}else if(!$("open-filters").matches(':focus')){$("filter-panel").hidden=true;$("open-filters").setAttribute("aria-expanded","false");}}
mobile.addEventListener('change',updateFilterPanel);updateFilterPanel();
function openResearch(){
  $("research-browser").hidden=false;
  $("browse-research").setAttribute("aria-expanded","true");
  $("research-heading").focus();
}
$("browse-research").addEventListener("click",openResearch);
$("close-research").addEventListener("click",()=>{
  $("research-browser").hidden=true;
  $("browse-research").setAttribute("aria-expanded","false");
  $("browse-research").focus();
});
$("retry").addEventListener("click",()=>{void catalogState.load();});
$("file").addEventListener("change",e=>{
  const file=e.target.files?.[0];if(!file)return;
  // Expose the genuine import state/result, including failed local reads.
  $("research-browser").hidden=false;
  $("browse-research").setAttribute("aria-expanded","true");
  void catalogState.importFile(file);
  e.target.value=""; // Allow retrying the same file after failure.
});
function t(k){return copy[state.locale][k];}
function operationalText(){return t({loading:"loading",unavailable:"unavailable",error:"loadError",invalid:"invalidData",empty:"emptyData",ready:"readyData"}[state.status]);}
function placeName(p){
  const supplied=localized(p,"name",state.locale,true)||localized(p,"canonical_name",state.locale,true);
  return supplied && supplied!==placeId(p) ? supplied : t("placeNameMissing");
}
function name(r){return localized(r,"name",state.locale,true)||localized(r,"canonical_name",state.locale,true)||localized(r,"title",state.locale,true)||t("notTranslated");}
function label(r,k){return localized(r,k,state.locale,false)||t("notTranslated");}
function showDate(raw){if(!raw)return t("none");const d=new Date(raw);return Number.isNaN(d.getTime())?t("unknown"):new Intl.DateTimeFormat(state.locale,{dateStyle:"medium",timeStyle:"short"}).format(d);}
function render(){
  const restoreResearchFocus=!state.catalog && ($("detail").contains(document.activeElement)||$("places-list").contains(document.activeElement));
  document.documentElement.lang=state.locale==="zh-TW"?"zh-Hant":state.locale;
  document.title=t("pageTitle");
  $("skip-link").textContent=t("skipToContent");
  for(const [id,key] of Object.entries({"language":"languageAria","source-strip":"provenanceAria","sidebar":"placesAria","detail":"opportunitiesAria"}))$(id).setAttribute("aria-label",t(key));
  for(const [id,key] of Object.entries({"subtitle":"subtitle","language-label":"language","eyebrow":"eyebrow","headline":"headline","intro":"intro","source-label":"source","updated-label":"updated","loaded-label":"loaded","import-heading":"importHeading","import-help":"importHelp","upload-label":"upload","places-heading":"places","search-label":"search","footer-copy":"footer"}))$(id).textContent=t(key);
  $("search").placeholder=t("search");
  for(const [id,key] of Object.entries({"date-status":"dateStatus","forecast-status":"forecastStatus","forecast-help":"forecastHelp","browse-research":"browseResearch","close-research":"closeResearch","research-heading":"researchHeading","research-scope":"researchScope","tools-heading":"toolsHeading","source-heading":"sourceHeading","clear-search":"clearSearch","evaluations-link":"evaluationsLink"}))$(id).textContent=t(key);
  for(const [id,key] of Object.entries({"open-filters":"openFilters","close-filters":"closeFilters","topic-heading":"topicHeading","clear-filters":"clearFilters","sort-status":"sortStatus"}))$(id).textContent=t(key);
  $("data-status").textContent=operationalText();
  $("data-state").setAttribute("data-status",state.status);
  $("retry").textContent=t(state.status==="ready"?"reload":"retry");
  $("retry").disabled=state.status==="loading";
  $("search").disabled=!state.catalog;
  $("detail").setAttribute("aria-busy",String(state.status==="loading"));
  $("source-value").textContent=state.source||t("none");
  $("source-commit-label").textContent=state.catalog?.metadata.source_index_commit_sha?t("indexCommit"):researchCopy[state.locale].sourceCommit;
  $("source-commit-value").textContent=state.catalog?.metadata.source_index_commit_sha||state.catalog?.metadata.source_commit_sha||t("unknown");
  $("updated-value").textContent=showDate(state.catalog?.generated_at);
  $("loaded-value").textContent=showDate(state.loaded);
  renderTopics();
  renderPlaces();renderDetail();
  renderMember();
  // CL-UI-55: surface the favorites offline fallback notice in the active locale.
  let favNoticeEl=$("fav-notice");
  if(state.favNotice){
    if(!favNoticeEl){favNoticeEl=node("p","fav-notice");favNoticeEl.id="fav-notice";favNoticeEl.setAttribute("role","status");document.body.appendChild(favNoticeEl);}
    favNoticeEl.hidden=false;
    favNoticeEl.textContent=favoritesFallbackMessage(state.locale);
  }else if(favNoticeEl)favNoticeEl.hidden=true;
  if(restoreResearchFocus && !$("research-browser").hidden)$("research-heading").focus();
}
function activeIndex(){
  if(!researchIndex || !state.catalog || !state.verifiedBundle)return null;
  try{return validateBrowseIndex(researchIndex,state.catalog);}catch{return null;}
}
function renderTopics(){
  const target=$("topic-options");target.replaceChildren();
  const index=activeIndex();
  $("topic-filters").hidden=!index;
  if(!index)return;
  for(const topic of index.topic_index.topics){
    const label=node("label","topic-option");const input=node("input");input.type="checkbox";input.value=topic.topic_id;input.checked=selectedTopics.has(topic.topic_id);
    input.addEventListener("change",()=>{if(input.checked)selectedTopics.add(topic.topic_id);else selectedTopics.delete(topic.topic_id);renderPlaces();renderDetail();});
    label.append(input,node("span","",displayLocalizedName(topic.name_i18n,state.locale)));target.append(label);
  }
}
function matchingRows(){
  if(!state.catalog)return [];
  const index=activeIndex();
  if(index)return browse(index,state.catalog,{search:$("search").value,topicIds:[...selectedTopics],locale:state.locale});
  if(state.catalog.metadata.source_index_commit_sha && state.verifiedBundle)return [];
  const q=$("search").value.trim().normalize('NFKC').toLocaleLowerCase();
  if(selectedTopics.size)return [];
  return state.catalog.places.filter(p=>[placeName(p),placeId(p),...LOCALES.map(l=>localized(p,"name",l,true))]
    .filter(Boolean).some(v=>String(v).normalize('NFKC').toLocaleLowerCase().includes(q)))
    .map(p=>({place:p,opportunities:state.catalog.opportunities.filter(o=>linkedPlaceId(o)===placeId(p))}));
}
function renderPlaces(){
  const focusedId=document.activeElement?.getAttribute?.("data-place-id");
  const list=$("places-list");list.replaceChildren();$("clear-search").hidden=true;
  const matches=matchingRows();$("place-count").textContent=t("resultCount")+": "+matches.length;
  if(state.verifiedBundle && state.catalog?.metadata.source_index_commit_sha && !activeIndex())indexInvalid=true;
  if(!state.catalog)return;
  if(!matches.length){list.append(node("p","muted",indexInvalid?t("indexInvalid"):t("noMatches")));$("clear-search").hidden=!$("search").value && !selectedTopics.size;return;}
  for(const {place:p,opportunities} of matches){const id=placeId(p);const b=node("button","place-button");b.type="button";b.setAttribute("data-place-id",id);b.setAttribute("aria-current",String(state.selected===id));b.append(node("strong","",placeName(p)),node("small","",id+" · "+t("opportunities")+": "+opportunities.length+" · "+t("researchOnly")));b.addEventListener("click",()=>{catalogState.select(id);});list.append(b);if(id===focusedId)b.focus();}
}
function empty(title,description){const box=node("div","empty");box.append(node("div","glyph","◉"),node("h2","",title),node("p","muted",description));return box;}
function infoBox(title,value){const dl=node("dl","context");dl.append(node("dt","",title),node("dd","",value||t("unknown")));return dl;}
function appendLink(parent,url,text){const safe=safeUrl(url);if(!safe)return;const a=node("a","",text);a.href=safe;a.target="_blank";a.rel="noopener noreferrer";parent.append(a);}
function relationText(r){
  if(!r)return t("unknown");
  const parts=[[t("distance"),relationValue(r.distance,r.distance_unit)],[t("azimuth"),relationValue(r.azimuth,r.azimuth_unit)],[t("elevation"),relationValue(r.elevation_angle,r.elevation_angle_unit)]];
  return parts.map(([k,v])=>k+": "+(v||t("unknown"))).join(" · ");
}
function renderDetail(){
  const target=$("detail");
  const openIds=[...target.querySelectorAll("details[open]")].map(d=>d.getAttribute("data-opportunity-id"));
  const focused=document.activeElement;
  const focusId=target.contains(focused) ? focused?.parentElement?.getAttribute("data-opportunity-id") : null;
  target.replaceChildren();if(!state.catalog)return;
  const c=state.catalog;const match=matchingRows().find(x=>placeId(x.place)===state.selected);
  if(!match){target.append(empty(t("noMatches"),""));return;}
  const p=match.place;
  target.append(node("h2","",placeName(p)));
  target.append(node("p","meta",t("unknownMetadata")));
  const opps=match.opportunities;
  target.append(node("p","meta",t("opportunities")+": "+opps.length));
  if(!opps.length){target.append(empty(t("noneOpp"),""));return;}
  target.append(node("p","topic-list-heading",t("topicsHere")));
  target.append(node("p","topic-scope",t("topicScope")));
  const topicLinks=node("nav","topic-jump-list");topicLinks.setAttribute("aria-label",t("topicsHere"));
  const topicList=node("ul");
  for(const opp of opps){
    const li=node("li"),a=node("a","",name(opp));
    a.href="#"+encodeURIComponent("topic-"+opportunityId(opp));li.append(a);topicList.append(li);
  }
  topicLinks.append(topicList);target.append(topicLinks);
  for(const opp of opps)renderOpportunity(target,opp,c,p);
  for(const details of target.querySelectorAll("details")){
    const id=details.getAttribute("data-opportunity-id");
    details.open=openIds.includes(id);
    if(id===focusId)details.querySelector("summary").focus();
  }
}
function renderOpportunity(target,opp,c,place){
  const oid=opportunityId(opp);
  const topic=researchTopic(c,opp,state.locale);
  const card=node("article","opportunity");
  card.setAttribute("data-opportunity-id",oid);
  const heading=node("h3","",name(opp));heading.id="topic-"+oid;heading.tabIndex=-1;
  card.setAttribute("aria-labelledby",heading.id);
  const top=node("div","opportunity-head");top.append(heading,node("span","pill",t("researchOnly")));card.append(top);
  // CL-UI-55: cloud-backed favorite star. The toggle posts to
  // /api/v1/favorites (member session or anonymous device id); on failure
  // the local chaselights_favs_v2 list stands and the trilingual notice shows.
  const placeKey=placeId(place);
  const star=node("button","fav-star");
  star.type="button";star.setAttribute("data-fav-place",placeKey);
  star.textContent=favoriteIds.has(placeKey)?"★":"☆";
  const starOn=favoriteIds.has(placeKey);
  star.setAttribute("aria-pressed",String(starOn));
  star.setAttribute("aria-label",t(starOn?"favStarRemove":"favStarAdd"));
  star.title=star.getAttribute("aria-label");
  star.addEventListener("click",async()=>{
    const adding=!favoriteIds.has(placeKey);
    if(adding)favoriteIds.add(placeKey);else favoriteIds.delete(placeKey);
    persistFavorites();
    syncStarButtons();
    const ids=await favoritesClient.toggle(placeKey,adding);
    if(Array.isArray(ids)){favoriteIds=new Set([...favoriteIds,...ids]);persistFavorites();syncStarButtons();}
  });
  top.append(star);
  const topics=activeIndex()?.topic_index.opportunity_topics.find(x=>x.opportunity_id===oid)?.topic_ids||[];
  if(topics.length)card.append(node("p","meta",topics.map(id=>displayLocalizedName(activeIndex().topic_index.topics.find(x=>x.topic_id===id)?.name_i18n,state.locale)).join(" · ")));
  else card.append(node("p","meta",t("unclassified")));
  const rc=researchCopy[state.locale],prov=opp.provenance||{};
  const guide=node("section","topic-guide");guide.append(node("h4","",t("topicGuide")));
  guide.append(node("p","opportunity-description",topic.description||t("descriptionMissing")));
  guide.append(node("h5","",t("topicTargets")));
  if(topic.targets.length){const ul=node("ul","topic-targets");for(const text of topic.targets)ul.append(node("li","",text));guide.append(ul);}
  else guide.append(node("p","muted",t("targetsMissing")));
  card.append(guide);
  card.append(node("p","framing-note",t("framingHint")));
  const zones=c.camera_zones.filter(z=>(opp.camera_zone_ids||[]).includes(z.camera_zone_id)||z.opportunity_id===oid);
  const subjects=c.subject_geometries.filter(x=>(opp.subject_geometry_ids||[]).includes(x.subject_geometry_id)||x.opportunity_id===oid);
  const relations=c.view_relations.filter(r=>r.opportunity_id===oid);
  const allConditions=c.conditions.filter(x=>x.opportunity_id===oid && x.domain!=="ACCESS_SAFETY");
  const accessAdvisories=(c.access_advisories||[]).filter(x=>x.opportunity_id===oid);
  const unknowns=c.unknowns.filter(x=>x.opportunity_id===oid);
  const refs=new Set([...(opp.evidence_refs||[]),...allConditions.flatMap(x=>x.evidence_refs||[])]);
  const ev=c.evidence.filter(x=>refs.has(x.evidence_id)||x.opportunity_id===oid);

  // Research role describes importance; mode describes how it would be checked.
  // Neither axis is a current PASS/FAIL/UNKNOWN result or an approved Guide.
  const decision=node("section","decision-core");
  decision.append(node("h4","",t("topicConditions")),node("p","condition-scope",t("topicConditionsHelp")));
  const timeSummary=localized(opp,"sky_geometry_summary",state.locale)||localized(opp,"season_time_summary",state.locale);
  if(timeSummary)decision.append(node("p","meta",t("time")+": "+timeSummary));
  // Site access/closure is advisory-only; never render it as a required
  // photographic condition, blocker or a reason to change the weather verdict.
  for(const [role,title] of [["REQUIRED","required"],["QUALITY","quality"]]){
    const items=topic.conditions.filter(x=>x.role===role);
    if(!items.length)continue;
    decision.append(node("h5","",t(title)),node("p","condition-role-help",t(title+"Help")));
    const ul=node("ul");
    for(const condition of items)ul.append(renderTopicCondition(condition));
    decision.append(ul);
  }
  const otherConditions=topic.conditions.filter(x=>x.role===null);
  if(otherConditions.length){const ul=node("ul");for(const condition of otherConditions)ul.append(renderTopicCondition(condition));decision.append(node("h5","",t("otherConditions")),ul);}
  if(!topic.conditions.length)decision.append(node("p","muted",t("conditionsMissing")));
  // True photographic blockers remain separate from independently sourced
  // area/road/viewpoint closure and lawful-entry warnings.
  const photoBlockers=topic.conditions.filter(x=>x.role==="BLOCKER");
  card.append(decision);
  if(photoBlockers.length){
    const risk=node("section","decision-risks");
    risk.append(node("h4","",t("blocker")),node("p","condition-role-help",t("blockerHelp")));
    const ul=node("ul");
    for(const item of photoBlockers)ul.append(renderTopicCondition(item));
    risk.append(ul);card.append(risk);
  }
  const access=node("section","access-advisories");
  access.setAttribute("role","note");
  access.append(node("h4","",rc.accessNotes));
  const accessItems=[
    ...accessAdvisories.map(x=>localized(x,"human_description",state.locale)||label(x,"description")),
    ...zones.flatMap(x=>[localized(x,"access_notes",state.locale),localized(x,"safety_notes",state.locale)]).filter(Boolean)
  ];
  if(accessItems.length){
    const ul=node("ul");for(const item of [...new Set(accessItems)])ul.append(node("li","",item));access.append(ul);
  }else access.append(node("p","muted",rc.riskNotProvided));
  card.append(access);
  if(unknowns.length){const unknown=node("section","decision-unknowns");unknown.append(node("h4","",rc.unknownMain));const ul=node("ul");for(const x of unknowns)ul.append(node("li","",localized(x,"text",state.locale)||t("notTranslated")));unknown.append(ul);card.append(unknown);}


  // Arrival navigation is distinct from camera context and the photographed subject.
  const nav=place.navigation_target||opp.navigation_target||null;
  const action=navigationAction(nav);
  if(action&&action.kind==="directions"){const a=node("a","nav-action",t("directions"));a.href=action.url;a.target="_blank";a.rel="noopener noreferrer";card.append(a);}
  else card.append(node("p","nav-disabled",t("navPending")));
  const evalRow=c.evaluations.find(e=>e.opportunity_id===oid);
  const runtime=runtimeEvaluation(evalRow);
  const assessment=node("section","topic-assessment");assessment.append(node("h4","",t("assessmentHeading")),node("p","automation-status",t("automationUnavailable")));
  assessment.append(node("p",runtime?"meta":"notice",runtime?(t("runtimeReady")+": "+(localized(runtime,"verdict",state.locale)||t("unknown"))):t("runtime")));
  card.append(assessment);
  const liveSec=node("section","topic-live-eval");
  liveSec.append(node("h4","",t("evalLiveTitle")));
  liveSec.append(node("p","automation-status",t("evalLiveNone")));
  card.append(liveSec);
  const EVAL_METRICS={cloud_cover_low:{"zh-TW":"低雲",en:"Low cloud",ja:"下層雲",unit:"%"},cloud_cover_mid_and_high:{"zh-TW":"中高雲",en:"Mid+high cloud",ja:"中上層雲",unit:"%"},cloud_cover_total:{"zh-TW":"總雲量",en:"Total cloud",ja:"雲量",unit:"%"},wind_speed_10m:{"zh-TW":"風速",en:"Wind",ja:"風速",unit:"m/s"},wind_speed_850hpa:{"zh-TW":"850hPa風速",en:"850hPa wind",ja:"850hPa風速",unit:"m/s"},precipitation:{"zh-TW":"降水",en:"Precipitation",ja:"降水",unit:"mm"},aod_550nm:{"zh-TW":"氣膠光學厚度",en:"Aerosol optical depth",ja:"エアロゾル光学的厚度",unit:""},visibility:{"zh-TW":"能見度",en:"Visibility",ja:"視程",unit:"km"},relative_humidity_2m:{"zh-TW":"相對濕度",en:"Humidity",ja:"相対湿度",unit:"%"},relative_humidity_925hpa:{"zh-TW":"925hPa濕度",en:"925hPa humidity",ja:"925hPa湿度",unit:"%"},relative_humidity_850hpa:{"zh-TW":"850hPa濕度",en:"850hPa humidity",ja:"850hPa湿度",unit:"%"},temperature_2m:{"zh-TW":"氣溫",en:"Temperature",ja:"気温",unit:"°C"},temperature_delta_850_925_c:{"zh-TW":"逆溫指標",en:"Inversion index",ja:"逆転指標",unit:"°C"},lcl_height_m_agl:{"zh-TW":"雲底高度(LCL)",en:"Cloud base (LCL)",ja:"雲底高度(LCL)",unit:"m"},cloud_base_height:{"zh-TW":"雲底高度窗",en:"Cloud base window",ja:"雲底高度窓",unit:"m"},sunrise_time_window:{"zh-TW":"日出窗口",en:"Sunrise window",ja:"日の出窓",unit:""},sunset_window:{"zh-TW":"日落窗口",en:"Sunset window",ja:"日没窓",unit:""},blue_hour_window:{"zh-TW":"藍調窗口",en:"Blue hour window",ja:"ブルーアワー窓",unit:""},golden_hour_window:{"zh-TW":"黃金時刻窗",en:"Golden hour window",ja:"ゴールデンアワー窓",unit:""},astronomical_darkness:{"zh-TW":"天文黑暗",en:"Astronomical darkness",ja:"天文学的暗闇",unit:""},moon_altitude:{"zh-TW":"月高角",en:"Moon altitude",ja:"月高度",unit:"°"},moon_illumination_fraction:{"zh-TW":"月照亮百分比",en:"Moon illumination",ja:"月照率",unit:"%"},moon_target_separation_deg:{"zh-TW":"月目標角距",en:"Moon separation",ja:"月と対象の角距離",unit:"°"},moon_illuminance_proxy:{"zh-TW":"月照強度",en:"Moon illumination proxy",ja:"月照強度",unit:""},galactic_core_altitude:{"zh-TW":"銀河核心高度",en:"Galactic core altitude",ja:"銀河中心高度",unit:"°"},seasonal_state:{"zh-TW":"花季狀態",en:"Seasonal state",ja:"季節状態",unit:""},water_surface_state:{"zh-TW":"水面狀態",en:"Water surface state",ja:"水面状態",unit:""},water_reflection_state:{"zh-TW":"水面平靜度",en:"Water reflection state",ja:"水面の静けさ",unit:""},landform_present:{"zh-TW":"地形存在",en:"Landform present",ja:"地形存在",unit:""},river_flow_state:{"zh-TW":"河川流量狀態",en:"River flow state",ja:"河川流量状態",unit:""},spring_tide_state:{"zh-TW":"非大潮帶",en:"outside the spring-tide band",ja:"大潮帯の外",unit:""},venue_open_window:{"zh-TW":"營業時間窗",en:"Venue open window",ja:"営業時間窓",unit:""},fog_state:{"zh-TW":"霧狀態",en:"Fog state",ja:"霧状態",unit:""},soft_light_window:{"zh-TW":"柔光時窗",en:"Soft light window",ja:"柔光窓",unit:""},morning_window:{"zh-TW":"晨窗",en:"Morning window",ja:"朝の窓",unit:""},city_night_window:{"zh-TW":"非拍攝時段",en:"outside shooting window",ja:"撮影時間帯外",unit:""},daylight_window:{"zh-TW":"非拍攝時段",en:"outside shooting window",ja:"撮影時間帯外",unit:""},cloud_cover_mid:{"zh-TW":"中雲",en:"Mid cloud",ja:"中層雲",unit:"%"},legacy_drift_ice:{"zh-TW":"無流冰",en:"no drift ice",ja:"流氷なし",unit:""},legacy_long_exposure:{"zh-TW":"長曝條件",en:"long-exposure conditions off",ja:"長時間露出の条件外",unit:""},legacy_mountain_view:{"zh-TW":"條件不合",en:"conditions not met",ja:"条件が満たされず",unit:""},legacy_reflection:{"zh-TW":"條件不合",en:"conditions not met",ja:"条件が満たされず",unit:""},legacy_tide:{"zh-TW":"潮位不合",en:"tide not in range",ja:"潮位が適域外",unit:""},light_direction:{"zh-TW":"光向不合",en:"wrong light direction",ja:"光の向きが悪い",unit:""},light_window:{"zh-TW":"非日照時段",en:"outside daylight hours",ja:"日照時間帯外",unit:""},moonrise_moonset_separation_h:{"zh-TW":"月位置",en:"moon position",ja:"月の位置",unit:"h"},nearshore_surf_state:{"zh-TW":"浪大",en:"heavy surf",ja:"うねり",unit:""},noctiluca_concentration:{"zh-TW":"藻量不足",en:"bioluminescence too sparse",ja:"夜光虫が少ない",unit:""},relative_humidity_600hpa:{"zh-TW":"濕度不合",en:"humidity not in range",ja:"湿度が適域外",unit:"%"},relative_humidity_700hpa:{"zh-TW":"濕度不合",en:"humidity not in range",ja:"湿度が適域外",unit:"%"},temperature_delta_700_600_c:{"zh-TW":"大氣不合",en:"atmosphere not in range",ja:"大気条件外",unit:"°C"},temperature_delta_850_700_c:{"zh-TW":"大氣不合",en:"atmosphere not in range",ja:"大気条件外",unit:"°C"},volcanic_activity:{"zh-TW":"火山條件",en:"volcanic conditions off",ja:"火山の条件外",unit:""},wind_speed_600hpa:{"zh-TW":"風強",en:"strong wind",ja:"強風",unit:"m/s"},wind_speed_700hpa:{"zh-TW":"風強",en:"strong wind",ja:"強風",unit:"m/s"},alpenglow_window:{"zh-TW":"非金山窗",en:"outside alpenglow band",ja:"アルペングロー帯外",unit:""},clear_streak_hours:{"zh-TW":"晴窗不足",en:"clear window too short",ja:"晴れ窓不足",unit:""},snow_cover_state:{"zh-TW":"無雪",en:"no snow",ja:"雪なし",unit:""},snow_depth:{"zh-TW":"無積雪",en:"no snow cover",ja:"積雪なし",unit:""},snowfall:{"zh-TW":"無降雪",en:"no snowfall",ja:"降雪なし",unit:""},in_cloud_fog:{"zh-TW":"雲霧籠罩",en:"Enveloped in cloud",ja:"雲霧に包まれる",unit:""},data_contradiction:{"zh-TW":"資料矛盾",en:"Conflicting data",ja:"データ矛盾",unit:""},cloud_sea_inversion:{"zh-TW":"雲海雲底無法驗證",en:"cloud-sea deck unverifiable",ja:"雲海の雲底は検証不能",unit:""},fog_visibility:{"zh-TW":"濃霧",en:"Fog",ja:"濃霧",unit:""},season_window_policy:{"zh-TW":"非花季",en:"Off-season",ja:"季節外",unit:""},venue_hours_policy:{"zh-TW":"未開放",en:"Closed",ja:"営業時間外",unit:""},data_floor:{"zh-TW":"資料不足",en:"Not enough data",ja:"データ不足",unit:""},daylight_subject_window:{"zh-TW":"天黑",en:"dark",ja:"日没後",unit:""},air_quality_class:{"zh-TW":"空氣霧霾",en:"Air quality",ja:"空気の濁り",unit:""}};
  // CL-UI-110 (CHALLENGER-18): fail-closed label lookup — a missing key
  // never falls back to the raw internal metric name (vocab leak); it
  // renders an honest '?' and warns so the gap is visible in logs.
  const evalMetricLabel=m=>{const d=EVAL_METRICS[m];if(!d){console.warn('[v2] metric label missing:',m);return '?';}return d[state.locale]||d.en};
  const evalThreshold=c=>{const op=c.operator||"none",th=c.threshold;if(op==="none"||th==null)return "";if(op==="between"&&Array.isArray(th))return `${th[0]}–${th[1]}`;const sym={lt:"<",lte:"≤",gt:">",gte:"≥",eq:"="}[op]||op;return `${sym}${th}`};
  const evalValue=(v,locale)=>{if(v==null)return "—";if(v===true||v==="satisfied")return t("evalInWin");if(v===false||v==="unsatisfied")return t("evalOutWin");if(v==="declared")return t("evalDeclared");return String(v)};
  const liveVerdict=v=>v==="PASS"?t("evalPass"):v==="FAIL"?t("evalFail"):t("unknown");
  (async()=>{
    try{
      const pid=place.place_id||place.id||null;
      if(!pid)throw 0;
      const res=await fetch(`evaluations-details/${encodeURIComponent(pid)}.json?v=${Date.now()}`,{cache:"no-store"});
      if(!res.ok)throw 0;
      const detail=await res.json();
      const evalOpp=detail.opportunities&&detail.opportunities.find(x=>x.opportunity_id===oid);
      const snap=evalOpp&&evalOpp.live&&evalOpp.live.now;
      const nextGood=evalOpp&&evalOpp.live&&evalOpp.live.next_good;
      liveSec.innerHTML="";
      liveSec.append(node("h4","",t("evalLiveTitle")));
      if(!snap){liveSec.append(node("p","automation-status",t("evalLiveNone")));return;}
      liveSec.append(node("p","live-stamp",`${t("evalNow")}: ${snap.local} · ${snap.status==="GUIDANCE_SATISFIED"?"GUIDANCE":"—"}`));
      const table=document.createElement("table");table.className="live-eval-table";
      const headRow=document.createElement("tr");
      for(const label of [t("evalLiveCond"),t("evalLiveValue"),t("evalLiveThreshold"),t("evalLiveVerdict")]){
        const th=document.createElement("th");th.textContent=label;headRow.append(th);
      }
      table.append(headRow);
      for(const c of snap.conditions){
        const tr=document.createElement("tr");
        for(const v of [evalMetricLabel(c.metric),evalValue(c.value,state.locale),evalThreshold(c),liveVerdict(c.verdict)]){
          const td=document.createElement("td");td.textContent=v;tr.append(td);
        }
        table.append(tr);
      }
      liveSec.append(table);
      if(nextGood)liveSec.append(node("p","meta",`${t("evalLiveNext")}: ${nextGood.local}`));
      const link=node("a","eval-live-link",t("evalLiveLink"));
      link.href="./evaluations.html?v=20261030a";link.rel="noopener";
      liveSec.append(link);
    }catch(e){liveSec.append(node("p","muted","eval-load-error: "+(e&&e.message||e)));}
  })();

  // Geometric/camera research stays available, but never implies a mandatory viewpoint.
  const details=node("details","technical");details.setAttribute("data-opportunity-id",oid);details.append(node("summary","",t("advanced")));
  details.append(node("p","meta",t("placeIdentity")+": "+placeId(place)),node("p","meta",oid));
  details.append(node("p","meta",rc.catalog+": "+(prov.source_catalog||t("unknown"))+" · "+rc.revision+": "+(prov.source_revision||t("unknown"))));
  const pin=c.metadata.source_pins?.[oid];
  if(pin)details.append(node("p","meta",t("canonicalPin")+": "+pin.source_commit_sha+" / "+pin.source_blob_sha));
  details.append(node("p","meta",rc.imported+": "+showDate(prov.imported_at)+" · "+rc.readiness+": "+(opp.readiness?.research_level||t("unknown"))+" · "+rc.review+": "+(prov.review_status||t("unknown"))));

  const group=node("div","");
  group.append(node("h4","",rc.technicalGeometry));
  const grid=node("div","context-grid");
  grid.append(infoBox(t("camera"),zones.map(z=>name(z)+(z.geometry_status==="unknown"?" ["+t("unknown")+"]":"")).join(" · ")||t("unknown")));
  grid.append(infoBox(t("subject"),subjects.map(x=>name(x)+(geometryType(x)?" ["+geometryType(x)+"]":"")).join(" · ")||t("unknown")));
  grid.append(infoBox(t("access"),localized(nav,"label",state.locale,true)||nav?.status||t("unknown")));
  group.append(grid);
  group.append(node("p","relation",t("relation")+": "+(relations.length?relations.map(relationText).join(" | "):t("unknown"))));
  if(accessAdvisories.length){
    group.append(node("h4","",rc.accessNotes));
    const ul=node("ul");
    for(const warning of accessAdvisories)ul.append(node("li","",localized(warning,"human_description",state.locale)||t("notTranslated")));
    group.append(ul);
  }
  if(zones.length){group.append(node("h4","",rc.accessNotes));const ul=node("ul");for(const z of zones)ul.append(node("li","",name(z)+": "+(localized(z,"access_notes",state.locale)||t("notTranslated"))+" · "+(localized(z,"safety_notes",state.locale)||t("notTranslated"))));group.append(ul);}
  for(const [role,title] of [["REQUIRED","required"],["BLOCKER","blocker"],["QUALITY","quality"]]){
    const items=allConditions.filter(x=>x.role===role);
    if(!items.length)continue;
    group.append(node("h4","",t(title)));
    const ul=node("ul");
    for(const condition of items)ul.append(node("li","",localized(condition,"human_description",state.locale)||label(condition,"description")));
    group.append(ul);
  }
  if(unknowns.length){group.append(node("h4","",t("unknowns")));const ul=node("ul");for(const x of unknowns)ul.append(node("li","",localized(x,"text",state.locale)||t("notTranslated")));group.append(ul);}
  if(ev.length){group.append(node("h4","",t("evidence")));const ul=node("ul");for(const item of ev){const li=node("li","",item.evidence_id+" · "+(item.source||item.title||t("unknown"))+" ");appendLink(li,item.url,item.url);if(!item.url)li.append(node("span","muted"," · "+rc.missingEvidence));ul.append(li);}group.append(ul);}
  details.append(group);card.append(details);target.append(card);
}
function renderTopicCondition(condition){
  const li=node("li","topic-condition");li.setAttribute("data-condition-id",condition.id);
  li.append(node("p","condition-description",condition.description||t("notTranslated")));
  const context=node("p","condition-context");
  const domainKey={WEATHER:"weatherDomain",ASTRONOMY:"astronomyDomain",SEASON_TIME:"seasonDomain",GEOMETRY_COMPOSITION:"compositionDomain",SUBJECT_STATE:"subjectDomain",SPACE_WEATHER:"spaceDomain",OCEAN:"oceanDomain",HYDROLOGY:"waterDomain"}[condition.domain]||"otherDomain";
  const modeKey={GUIDANCE:"guidanceMode",VERIFY:"verifyMode",AUTO:"autoMode"}[condition.mode]||"modeMissing";
  context.append(node("span","condition-domain",t(domainKey)),node("span","condition-mode",t(modeKey)));li.append(context);
  return li;
}
render();
void catalogState.load();
// The bundled W2 index has a fixed byte digest. A missing or changed index
// cannot silently classify research as a recommendation.
async function loadResearchIndex(){
  try{
    const response=await fetch('./browse-index.v2.json',{cache:'no-store'});if(!response.ok)throw new Error('index HTTP');
    const raw=await response.text();const digest=await sha256(raw);
    if(digest!==BROWSE_INDEX_SHA256)throw new Error('index digest');
    researchIndex=JSON.parse(raw);indexInvalid=false;render();
  }catch{researchIndex=null;indexInvalid=true;render();}
}
void loadResearchIndex();
// --- Shell entry (CL-APP-02): member sign-in area + pull-to-refresh ---
// CL-APP-07: provider entries are fail-closed — /auth/config decides whether
// the Apple anchor exists at all; a provider without owner secrets never
// renders a button that answers 503.
let providerConfig={line:true,google:true,apple:false};
async function loadProviderConfig(){
  try{
    const res=await fetch(AUTH_CONFIG_ENDPOINT,{cache:"no-store"});
    if(res&&res.ok)providerConfig=parseAuthConfig(await res.json().catch(()=>null));
  }catch{/* unreachable worker: keep the last known (fail-closed) state */}
}
function renderMember(){
  const signed=Boolean(state.member);
  $("member-name").hidden=!signed;
  if(signed)$("member-name").textContent=t("memberLabel")+"： "+state.member.name;
  $("login-toggle").hidden=signed;
  $("login-toggle").textContent=t("memberLogin");
  $("login-line").textContent=t("memberLoginLine");
  $("login-google").textContent=t("memberLoginGoogle");
  $("login-apple").textContent=t("memberLoginApple");
  const open=!signed&&$("member-area").getAttribute("data-open")==="true";
  $("login-line").hidden=!open;
  $("login-google").hidden=!open;
  $("login-apple").hidden=!open||!providerConfig.apple;
  // CL-APP-07: 連結其他登入方式 (signed in only; the panel is state-driven).
  $("link-toggle").hidden=!signed;
  $("link-toggle").textContent=t("memberLinkToggle");
  const linkOpen=signed&&$("member-area").getAttribute("data-link-open")==="true";
  $("member-links").hidden=!linkOpen;
  if(linkOpen)void fillMemberLinks();
}
// One /auth/link/status pull per open; rebuilds status + start-link anchors +
// the email-verification row (LINE-style flow) inline, no new stylesheet.
let linkLinksInFlight=null;
function fillMemberLinks(){
  if(linkLinksInFlight)return linkLinksInFlight;
  const done=(ok)=>{linkLinksInFlight=null;return ok;};
  linkLinksInFlight=(async()=>{
    const box=$("member-links");
    try{
      const res=await fetch(AUTH_LINK_STATUS_ENDPOINT,{credentials:"same-origin",cache:"no-store"});
      if(!res||!res.ok)return done(false);
      const doc=parseLinkStatus(await res.json().catch(()=>null));
      if(!doc)return done(false);
      box.textContent="";
      const status=document.createElement("p");
      status.style.cssText="margin:6px 0;font-size:12px;color:#94a3b8";
      const names=doc.links.map(l=>l.provider.charAt(0).toUpperCase()+l.provider.slice(1));
      status.textContent=names.length?names.join("、"):t("memberLinkNone");
      box.appendChild(status);
      const linked={};doc.links.forEach(l=>{linked[l.provider]=true;});
      for(const p of ["line","google","apple"]){
        if(p===doc.user.provider||linked[p])continue;
        if(p==="apple"&&!providerConfig.apple)continue;
        const a=document.createElement("a");
        a.className="login-link";
        a.href=`/api/v1/auth/${p}/start?link=1`;
        a.textContent=t(`memberLink${p.charAt(0).toUpperCase()+p.slice(1)}`);
        a.style.cssText="display:inline-block;margin:0 6px 6px 0;padding:4px 10px;font-size:12px;border:1px solid #334155;border-radius:8px";
        box.appendChild(a);
      }
      // Email verification row: only meaningful without a verified email.
      if(!doc.verifiedEmail){
        const label=document.createElement("label");
        label.style.cssText="display:block;margin-top:6px;font-size:12px;color:#94a3b8";
        label.textContent=t("memberLinkEmailLabel");
        const input=document.createElement("input");
        input.type="email";
        input.style.cssText="display:block;width:100%;box-sizing:border-box;margin:4px 0;padding:4px 6px;font-size:12px;border:1px solid #334155;border-radius:6px;background:#0b1220;color:#e2e8f0";
        const btn=document.createElement("button");
        btn.type="button";
        btn.textContent=t("memberLinkEmailBtn");
        btn.style.cssText="padding:4px 10px;font-size:12px;border:1px solid #334155;border-radius:8px;cursor:pointer";
        btn.addEventListener("click",()=>void submitLinkEmail(input,btn));
        label.appendChild(input);label.appendChild(btn);
        box.appendChild(label);
      }
      return done(true);
    }catch{return done(false);}
  })();
  return linkLinksInFlight;
}
async function submitLinkEmail(input,btn){
  const email=(input.value||"").trim();
  btn.disabled=true;
  try{
    const res=await fetch(AUTH_LINK_START_ENDPOINT,{
      method:"POST",credentials:"same-origin",cache:"no-store",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({email})
    });
    showMemberNotice(res&&res.status===503?t("memberLinkEmailPending"):res&&res.ok?t("memberLinkEmailSent"):t("memberLinkError"));
    if(res&&res.ok)input.value="";
  }catch{showMemberNotice(t("memberLinkError"));}
  finally{btn.disabled=false;}
}
function showMemberNotice(text){
  const el=$("auth-error");
  if(!el)return;
  el.textContent=text;
  el.hidden=false;
  window.setTimeout(()=>{el.hidden=true;},8000);
}
// CL-API-07: a 429/5xx on /auth/me is transient — the member state is kept
// as-is (no 登入 flip) and a backoff retry re-checks later (1 s → 2 s → 4 s,
// max 3 attempts). Only a 401 with a failed refresh (fetchMember → null)
// decides signed-out.
let memberRetryAttempt=0,memberRetryTimer=0;
function scheduleMemberRetry(){
  if(memberRetryAttempt>=3)return;
  const delay=1000*Math.pow(2,memberRetryAttempt++);
  clearTimeout(memberRetryTimer);
  memberRetryTimer=setTimeout(()=>{void refreshMember();},delay);
}
async function refreshMember(){
  // CL-UI-57: on a signed-in -> signed-out transition the device-local cache
  // was the previous member's merged list — clear it so the next favorites
  // sync can neither re-display nor re-upload it.
  const prev=state.member;
  const next=await fetchMember();
  if(next===MEMBER_TRANSIENT){scheduleMemberRetry();}
  else{memberRetryAttempt=0;state.member=next;}
  if(prev&&!state.member)clearLocalFavorites();
  renderMember();
}
$("login-toggle").addEventListener("click",()=>{
  const area=$("member-area");
  area.setAttribute("data-open",area.getAttribute("data-open")==="true"?"false":"true");
  renderMember();
});
$("link-toggle").addEventListener("click",()=>{
  const area=$("member-area");
  area.setAttribute("data-link-open",area.getAttribute("data-link-open")==="true"?"false":"true");
  renderMember();
});
void loadProviderConfig().then(renderMember);
let refreshing=false;
// Refresh = re-fetch the published bundle digest AND the data (catalog +
// browse index); digest verification stays fail-closed, so a changed bundle
// can never silently pass.
async function refreshData(){
  if(refreshing)return;
  refreshing=true;
  $("pull-indicator").hidden=false;
  $("pull-indicator").textContent=t("refreshing");
  try{
    state.cloudDigest=await fetchCloudDigest();
    await loadResearchIndex();
    await catalogState.load();
    await refreshMember();
    await refreshFavorites();
  }finally{refreshing=false;$("pull-indicator").hidden=true;}
}
const pullToRefresh=createPullToRefresh({
  threshold:80,
  atTop:()=>{const el=document.scrollingElement;return !el||el.scrollTop<=0;},
  onRefresh:()=>{void refreshData();}
});
document.addEventListener("touchstart",pullToRefresh.handleTouchStart,{passive:true});
document.addEventListener("touchmove",pullToRefresh.handleTouchMove,{passive:true});
document.addEventListener("touchend",pullToRefresh.handleTouchEnd,{passive:true});
// CL-API-05: a failed OAuth callback lands here as ?auth_error=1 — show the
// trilingual retry notice once and clean the address bar.
(function showAuthErrorNotice(){
  const q=new URLSearchParams(window.location.search);
  if(!consumeAuthError(q))return;
  const rest=q.toString();
  try{window.history.replaceState(null,"",window.location.pathname+(rest?"?"+rest:"")+window.location.hash);}catch{}
  const el=$("auth-error");
  if(!el)return;
  el.textContent=authErrorMessage(state.locale);
  el.hidden=false;
  window.setTimeout(()=>{el.hidden=true;},8000);
})();
// CL-APP-07: the email-link verify click lands here with ?link_result=ok|error
// (possibly without a session). Show the tri-lingual notice, clean the URL,
// refresh the member state.
(function showLinkResultNotice(){
  const q=new URLSearchParams(window.location.search);
  const result=consumeLinkResult(q);
  if(!result)return;
  const rest=q.toString();
  try{window.history.replaceState(null,"",window.location.pathname+(rest?"?"+rest:"")+window.location.hash);}catch{}
  const el=$("auth-error");
  if(!el)return;
  el.textContent=linkResultMessage(state.locale,result);
  el.hidden=false;
  window.setTimeout(()=>{el.hidden=true;},8000);
  void refreshMember();
})();
void refreshMember();
// CL-UI-55: bootstrap favorites sync (upload local favorites, pull cloud list).
void refreshFavorites();
// CL-I18N-01: load the locale sidecar after first paint; missing keys keep the embedded copy.
// The sidecar must be applied to the language it was fetched for: a late
// resolve after the user switches language must never pour zh-TW copy into
// copy.en (the candidate smoke caught exactly that race).
const localeSidecars=new Map();
async function loadLocaleFor(lang){if(localeSidecars.has(lang))return true;try{const sidecar=await loadLocaleSidecar(lang);if(sidecar&&applyUiCopy(copy,lang,sidecar)){localeSidecars.set(lang,sidecar);return true;}}catch{}return false;}
(async()=>{const lang=state.locale;const ok=await loadLocaleFor(lang);if(ok&&state.locale===lang)render();})();
