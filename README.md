# 清華拾光：感染源

清華大學新竹校本部題材的非官方 2D 校園生存冒險。劇情、角色與試驗設施均為虛構。

## 開始遊玩

下載此分支後，在專案資料夾用 Python 3.14 安裝依賴並啟動。Windows 若以預設位置安裝 Python，也可以雙擊 **Play-Latest.cmd**。

```powershell
python -m pip install -r requirements.txt
python main.py
```

| 按鍵 | 操作 |
| --- | --- |
| WASD／方向鍵 | 移動 |
| Shift（按住） | 跑步 |
| E／Enter | 閱讀、翻找、交談或進出建築 |
| 滑鼠點道具欄／1–7 | 選擇道具 |
| 空白鍵 | 使用目前道具 |
| 滑鼠左鍵／右鍵 | 選中小刀時，在場景上點擊施放輕擊／重擊 |
| B | 已取得自行車時，在室外騎車或下車 |
| R | 在出入口旁開關門。室內教室門按 E 開關 |
| G | 暫時放下正在搬運的箱子或整箱解藥 |
| M／Q | 地圖／任務列表 |
| Esc／F11 | 暫停或返回／切換全螢幕 |

## 本版內容

- 夜雨校園首頁搭配深色應急介面。停電後，校園導覽圖會切換成手繪求生地圖，可查看上鎖入口、選取建築的側門、事件路標與近期目擊的感染者。隨機事件的結果畫面可直接開啟地圖。四段原創配樂已校準音量，場景切換時會漸變。
- 第一次開新遊戲會進入可跳過的操作教學。可練習移動、跑步、翻找補給及使用道具，也能試按地圖與任務快捷鍵。標題和暫停選單可重播教學。
- 遊戲從 17:42 開始，左上角顯示校園時間。17:45 停電。停電後接近本局的危機現場，或時間到 17:47 時，感染就會爆發。感染先集中在爆發點附近，接著進入擴散階段，最後依本局抽到的類型出現會繞路追蹤的跟影感染者，或藏在室內的伏擊感染者。
- 地圖上的 36 棟建築均可探索，開局隨機鎖上其中 3–5 棟。有 9 棟設兩個可使用的出入口，地圖會以黃色標示可能失守的入口，以紅叉標示感染者已占據的入口。通用鑰匙可重複用來解鎖建築及腳踏車。
- 36 棟建築的一樓採 2.5D，共有 43 處設備與補給互動。靠近藍色菱形按 E，可開備援燈、使用門閂、補水、休息或領取備品。使用紀錄會隨本局存檔。
- 部分一樓有可互動的窗。完整窗扇可開關，破窗後可進出館舍。破窗聲會引來感染者，翻越可能造成短暫外傷。工程三館和綜二館可在停電時把備援電切換到館內照明或側門。
- 疫情爆發後會出現館內事件。各館的選擇會影響房間能否進入、停電後的照明、追兵動向、撤離或補給。台達館有自己的事件候選，每局擇一出現。
- 同行者會隨玩家進出建築，落後或卡住時會追上或在附近重新集合。遭遇感染者時，有些同行者可能把玩家推開後逃走。在健康同行者和感染者都在近處時，可按 F 選擇留下同行者引開感染者。
- 按 Q 可查看主線進度、目前目的地、事件任務與剩餘時間。任務列表顯示已完成的主線和當前目標，完成一項才揭示下一項。線索和事件各有紀錄頁，按 M 可直接從任務列表開啟地圖。
- 45 個室內與 16 個戶外事件候選。每局每棟建築配置一個事件，戶外再抽 8–12 個。事件在感染爆發後出現，選擇可改變路標、物資、體力、隊伍，也可觸發搬運與救援。按 Q 可開啟事件紀錄。
- 主線從停電與首宗目擊感染開始，追到試驗區，再前往藥品暫存處。最後可實際打開隔離門、護送人員或搬運整箱解藥。搬箱會減速，可按 G 放下，箱子過不了窗。零號病人有穿過感染走廊折返取藥與救人的專屬選項。
- 新齋的《她還能說話》會決定庭安能否在最後接應傷者。也可把緊急解藥留給自己的同行者。主線公布取藥館舍後，可在外側用通用鑰匙開維修門。爆發後在館內出入口附近可請同行者留守，離開後履約接回的人，最後會協助開門或搬藥。結局會列出實際帶到出口的隔離區倖存者。
- 可切換繁體中文或英文。男女角色外觀有獨立的臉型、輪廓與衣裝，並可自訂名字、上衣、髮型、髮色和膚色。
- 敏捷型會短程衝刺，隱匿型可藏在室內外，跟影型會保持距離，投擲型會丟出可閃躲的雜物。投擲物可能造成短暫減速和感染。NPC 被咬後約 5.5 秒轉化。新局有 4% 機率抽到第零號，受咬或被污染的投擲物擊中也不會發病，仍會受一般外傷、飢餓和缺水影響。
- 自由探索時，晴朗、陰天、小雨、大雨和起霧每 6–10 個遊戲分鐘隨機切換。天氣會影響戶外移速、衝刺耗力、口渴，以及能看見多遠或讓感染者聽見多遠。HUD 有即時效果和變天預告，讀檔後會接續天氣。
- 右上角小地圖跟著玩家移動，放大顯示目前所在區域的道路、出入口及朝向。按 M 查看全校地圖。HUD 顯示外傷、踉蹌、疲勞等狀態。繃帶和小刀隨機藏在館內，繃帶可處理自己或同行者的外傷。球棒可擊退、擊暈或擊倒感染者，命中 8 次後損壞。小刀一次只打中一個目標，輕擊耗 11 點體力，重擊耗 25 點並需短暫蓄勢，出手後也有較長的收招空檔。
- 爆發前可和同學或館內 NPC 聊天，有人會提示備用鑰匙所在的館舍。開局附近有一把備用鑰匙，其他未上鎖館舍也有替代來源。
- 活著可存檔繼續；死亡或結局會結束當前存檔。設定和角色外觀另外保存。Windows 存檔位於 `%LOCALAPPDATA%\NTHUPixelAdventure\last-report`。舊版的存檔另存副本供保留。
- 原創背景音樂持續循環，追逐、停電和結局以漸變切換曲目。對話與片頭以文字呈現，保留雨聲及操作音效。

## 室內參考

36 棟建築的一樓採斜俯視。大廳、走廊和開放區直接可見。房間或教室關門時會遮住內部，靠近門按 E 後即可看見裡面並進入。已開啟的門會隨存檔保留。方向鍵及 WASD 依畫面方向移動。公開平面圖用來保留已確認的空間關係。校方僅公開房間名稱、照片或用途的樓層，依可確認區域重繪，未公開的相鄰動線使用遊戲化配置。

- 大禮堂採改建前禮堂的舞台、座席和前廳，李存敏館參考綠能教學研究用途安排展示區與公共通道，清華會館配置接待櫃臺、大廳和客房走廊。[大禮堂沿革](https://www.lib.nthu.edu.tw/events/2022/architecture/concerthall.html) · [李存敏館](https://nuclear.site.nthu.edu.tw/p/404-1071-302414.php?Lang=zh-tw) · [清華會館](https://ddfm.site.nthu.edu.tw/p/412-1494-16427.php)
- 生科一與生科二採各自的公開教學區與走廊，生科二飲水機放在一樓大廳右側。生醫工程館配置 101、120 與一樓報到區，清華實驗室配置奈微與材料科技服務區。醫輔大樓一樓安排衛保組櫃臺、候診和觀察區。[生科二飲水區](https://affairs.site.nthu.edu.tw/var/file/165/1165/img/179930847.pdf#page=1) · [生醫工程館借用資料](https://bmes.site.nthu.edu.tw/p/404-1360-301995.php?Lang=zh-tw) · [清華實驗室一樓](https://cnmm.site.nthu.edu.tw/p/412-1188-4201.php?Lang=zh-tw) · [衛保組空間服務](https://health.site.nthu.edu.tw/p/406-1001-245753%2Cr7587.php?Lang=zh-tw)
- 台積館配置一樓穿堂、孫運璿演講廳和 103 階梯教室。化工館、動機化學實驗館和舊育成中心依館舍用途安排公開教學及接待空間。[台積館場地清冊](https://www.ctm.nthu.edu.tw/assets/upload/images/2024/03/14/03d6e4ddd24a8a4a510a1366.pdf#page=3) · [館舍代碼](https://curricul.site.nthu.edu.tw/p/406-1208-50862%2Cr8507.php) · [校本部館舍圖](https://sa.site.nthu.edu.tw/var/file/480/1480/img/829929105.pdf#page=5)
- 材料科技館配置 R101-C 教學區，材料實驗館配置 102 研究室與通廊，合金實驗館以交接區和對外前室為主。[材料科技館 R101-C](https://mse.site.nthu.edu.tw/p/404-1298-179467.php?Lang=zh-tw) · [材料實驗館 102](https://tylin-lab.mse.nthu.edu.tw/news/2023-12-HGSH/) · [合金實驗館館舍資料](https://nscric.site.nthu.edu.tw/var/file/186/1186/img/882260228.pdf#page=1)

- 台達館一樓保留中央中庭、北排 105–107、兩翼 102–104／108–109 與南側電梯區。主入口與其中一個西側入口在本版可用。[清華光電 Open House 一樓平面圖，第 5 頁](https://www.pijh.hc.edu.tw/uploads/1648622049626MANGNHVY.pdf#page=5) · [校方外觀介紹](https://attractions.site.nthu.edu.tw/p/406-1515-187035%2Cr8697.php?Lang=zh-tw)
- 綜四參考一樓的郵局與公共服務配置，左側郵務區與右側教室採遊戲化動線。[綜四館官方介紹](https://attractions.site.nthu.edu.tw/p/406-1515-186944%2Cr8697.php?Lang=zh-tw) · [郵局據點](https://www.post.gov.tw/post/internet/I_location/index_map.jsp?prsb_no=006102-1)
- 劉炯朗館一樓依資工系介紹配置恐龍廳，仁齋加入一樓交誼廳、會議室和齋 K，行政大樓配置出納櫃臺及相對的 110／112 服務區。[資工系導覽](https://dcs.site.nthu.edu.tw/p/404-1174-1480.php) · [仁齋公共空間](https://rcollege.site.nthu.edu.tw/p/404-1103-228793.php?Lang=zh-tw) · [全球事務處位置](https://oga.site.nthu.edu.tw/p/412-1524-17816.php?Lang=zh-tw)
- 水木生活中心重繪一樓餐飲攤位與住宿組服務區。[一樓餐飲](https://yushan.site.nthu.edu.tw/p/412-1518-17643.php?Lang=zh-tw) · [住宿組位置](https://sthousing.site.nthu.edu.tw/p/406-1254-15899%2Cr1549.php?Lang=zh-tw)
- 綜二使用一樓藝術中心展場與通廊，綜三配置報到大廳及 101／107，物理館依 124 階梯教室安排座位與走道，化學館採公開的 R125 教室。[綜二展覽廳](https://attractions.site.nthu.edu.tw/p/406-1515-186992%2Cr8697.php?Lang=zh-tw) · [綜三一樓資料](https://www.math.nthu.edu.tw/download.php?dir=news&filename=00193e67e0d99001fb8bb349e51f1b80.pdf&title=%E5%85%AC%E5%91%8A%E5%85%A7%E5%AE%B9-%E7%AC%AC%E4%BA%8C%E9%9A%8E%E6%AE%B5%E7%AD%86%E8%A9%A6) · [物理館 124](https://phys.ncts.ntu.edu.tw/act/actnews/2025-45158336/home/NTHUCampusMap20250808) · [化學館 R125](https://law.site.nthu.edu.tw/var/file/326/1326/img/3379/308205212.pdf#page=2)
- 體育館一樓以器材室與候場區為主，小吃部保留餐飲櫃位、公用座位和飲水區。[體育室場館一覽](https://my.nthu.edu.tw/~physical/placeView.html) · [小吃部](https://yushan.site.nthu.edu.tw/p/412-1518-17642.php?Lang=zh-tw)
- 實齋採木地板交誼廳及飲水機，禮齋採二區包裹收發服務，義齋採一區值班與住宿庶務服務。[實齋公共空間](https://rcollege.site.nthu.edu.tw/p/404-1103-229277.php) · [實齋一樓飲水](https://affairs.site.nthu.edu.tw/var/file/165/1165/img/11204.pdf#page=2) · [服務中心分工](https://sthousing.site.nthu.edu.tw/p/406-1254-290396%2Cr1538.php?Lang=zh-tw)
- 工三參考一樓核心設備實驗室，人社分館 A 區一樓採中日文及西文書庫、館藏查詢電腦與自助影印。[工三一樓](https://web.ee.nthu.edu.tw/p/405-1175-305985%2Cc5181.php?Lang=zh-tw) · [人社分館樓層資訊](https://www.lib.nthu.edu.tw/library/hslib/index.html)

- 教育館依一樓平面圖安排西側入口、中庭與 113／115 的相對位置，115 地面、黑板與講桌參考課務組資料。室內動線有配合遊戲縮放。[一樓平面圖](https://thcollege.site.nthu.edu.tw/var/file/90/1090/img/397395079.pdf) · [115 教室](https://curricul.site.nthu.edu.tw/p/406-1208-210233,r1162.php?Lang=zh-tw)
- 旺宏館依後棟一樓導覽重畫斜向入口、聯合櫃臺、自助取書、知識集、輕學區與清沙龍。[旺宏館一樓導覽](https://www.lib.nthu.edu.tw/library/image/1F.jpg)
- 新齋採公開交誼廳照片的木地板、靠窗長桌、白圓桌、彩色座椅及深色沙發。公共走廊為遊戲中的簡化配置。[新齋公開照片](https://sthousing.site.nthu.edu.tw/p/404-1254-13727.php?Lang=zh-tw)
- 綜二與綜四以校方教室配置資料和公共服務機能為參考，工一使用 101 教室，綜三、物理館和化學館採教學公共空間的遊戲化配置。[課務組教室環境](https://curricul.site.nthu.edu.tw/p/404-1208-95066.php?Lang=zh-tw) · [工一 101](https://curricul.site.nthu.edu.tw/p/406-1208-10439,r1143.php?Lang=zh-tw) · [校本部導覽](https://www.nthu.edu.tw/campusmap)
- 仁、實、禮、義齋以住宿組的交誼廳或服務區照片畫出可見家具和材質。各公共空間接合動線、捷徑及事件裝置使用遊戲尺度。[仁齋](https://sthousing.site.nthu.edu.tw/p/404-1254-13650.php?Lang=zh-tw) · [實齋](https://sthousing.site.nthu.edu.tw/p/404-1254-13681.php?Lang=zh-tw) · [禮齋](https://sthousing.site.nthu.edu.tw/p/404-1254-13683.php?Lang=zh-tw) · [義齋](https://sthousing.site.nthu.edu.tw/p/404-1254-13635.php?Lang=zh-tw)


- 新增行政大樓、工三、劉炯朗館、水木生活中心和人社院室內。服務臺、典藏展示、餐飲與分館閱覽等空間為公開資料啟發的遊戲化配置。[行政大樓](https://general.site.nthu.edu.tw/p/404-1004-265849.php?Lang=zh-tw) · [劉炯朗館](https://secretary.site.nthu.edu.tw/p/405-1070-267691%2Cc8330.php) · [水木生活中心](https://yushan.site.nthu.edu.tw/p/412-1518-17643.php?Lang=zh-tw) · [人社分館](https://www.lib.nthu.edu.tw/library/hslib/)

## 驗證

```powershell
python -m unittest discover -s tests -v
python main.py --smoke-test outputs/last-report-smoke/report.json
```

以 `build_windows.ps1` 可將新版封裝為 Windows 視窗版 EXE。校園外部參考沿用 [MAP_REFERENCE.md](MAP_REFERENCE.md)。
