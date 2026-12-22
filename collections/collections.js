/* MTK-MEDIA Foreign Movie Collections (100+ Franchises) & IMDb/TMDb Top 250 Engine */
(function(W){
  const ARABIC_GROUP_RE = /عرب|مصر|خليج|شام|سوري|لبنان|مغرب|كوميديا عرب|أفلام عربية|افلام عربية|تركي|هندي|بوليوود|كوري|آسيو/i;

  function normTitle(s){
    return String(s || '')
      .toLowerCase()
      .replace(/\b(19|20)\d{2}\b/g, ' ')
      .replace(/\b(hd|4k|uhd|fhd|1080p|720p|web-?dl|bluray|blu-?ray|cam|ts|dvdrip|arabic|sub|dub|مترجم|مدبلج|فيلم|فلم|كامل|اون لاين|مشاهدة)\b/gi, ' ')
      .replace(/[\[\]\(\)\{\}\|•·–—:\-_,!?.'"’`]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function extractYear(m){
    if(m && m.year){
      const y = parseInt(String(m.year).slice(0,4), 10);
      if(y >= 1920 && y <= 2035) return y;
    }
    const nm = String((m && (m.name || m.title)) || '');
    const hit = nm.match(/\b(19[3-9]\d|20[0-3]\d)\b/);
    return hit ? parseInt(hit[1], 10) : 9999;
  }

  function extractPartNum(name){
    const s = String(name || '');
    const m1 = s.match(/(?:part|chapter|vol\.?|volume|episode|الجزء)\s*(\d{1,2})/i);
    if(m1) return parseInt(m1[1], 10);
    const m2 = s.match(/\s(viii|vii|vi|iv|v|iii|ii)\b/i);
    if(m2){
      const map = {ii:2, iii:3, iv:4, v:5, vi:6, vii:7, viii:8};
      return map[m2[1].toLowerCase()] || 1;
    }
    const m3 = s.match(/\s([2-9]|1[0-2])(?:\s|$|\(|\[|:|-)/);
    if(m3) return parseInt(m3[1], 10);
    return 1;
  }

  function isForeignMovie(m){
    if(!m) return false;
    const grp = String(m.group || m.cat || '');
    if(ARABIC_GROUP_RE.test(grp)) return false;
    const nm = String(m.name || m.title || '');
    if(!nm) return false;
    // Must contain Latin letters (foreign cinema) and not Hebrew-only
    if(/[\u0590-\u05FF]/.test(nm)) return false;
    return /[a-zA-Z]{2,}/.test(nm);
  }

  function movieName(m){ return String((m && (m.name || m.title)) || ''); }
  function moviePoster(m){ return (m && (m.logo || m.poster || m.img || m.thumb)) || ''; }

  // Curated 100+ Iconic World / Hollywood Movie Franchises (Foreign Only)
  // [id, titleAr, titleEn, category, regex]
  const FRANCHISES = [
    // Superheroes & Comic Universes
    ['spiderman', 'سلسلة سبايدرمان', 'Spider-Man', 'أبطال خارقون', /\bspider[\s-]*man\b|\bspider[\s-]*verse\b/i],
    ['superman', 'سلسلة سوبرمان', 'Superman', 'أبطال خارقون', /\bsuperman\b|\bman of steel\b|\bbatman v superman\b/i],
    ['batman', 'سلسلة باتمان وفارس الظلام', 'Batman & Dark Knight', 'أبطال خارقون', /\bbatman\b|\bdark knight\b|\bjoker\b/i],
    ['avengers', 'سلسلة أفنجرز وعالم مارفل', 'Avengers & MCU', 'أبطال خارقون', /\bavengers\b|\biron man\b|\bcaptain america\b|\bthor\b|\bguardians of the galaxy\b|\bdoctor strange\b|\bblack panther\b|\bant-?man\b|\bcaptain marvel\b|\bshang-chi\b|\beternals\b|\bblack widow\b/i],
    ['ironman', 'سلسلة آيرون مان', 'Iron Man', 'أبطال خارقون', /\biron\s*man\b/i],
    ['thor', 'سلسلة ثور', 'Thor', 'أبطال خارقون', /\bthor\b(?:\s*:|\s+the|\s+ragnarok|\s+love|\s+\d|\s*$)/i],
    ['capamerica', 'سلسلة كابتن أمريكا', 'Captain America', 'أبطال خارقون', /\bcaptain america\b/i],
    ['xmen', 'سلسلة إكس مان وولفرين', 'X-Men & Wolverine', 'أبطال خارقون', /\bx[\s-]*men\b|\bwolverine\b|\blogan\b|\bnew mutants\b/i],
    ['deadpool', 'سلسلة ديدبول', 'Deadpool', 'أبطال خارقون', /\bdeadpool\b/i],
    ['venom', 'سلسلة فينوم', 'Venom', 'أبطال خارقون', /\bvenom\b/i],
    ['dc_universe', 'عالم دي سي · فرقة العدالة', 'DC Universe', 'أبطال خارقون', /\bjustice league\b|\baquaman\b|\bwonder woman\b|\bsuicide squad\b|\bshazam\b|\bblack adam\b|\bthe flash\b/i],
    ['guardians', 'حراس المجرة', 'Guardians of the Galaxy', 'أبطال خارقون', /\bguardians of the galaxy\b/i],
    ['blade', 'سلسلة بليد', 'Blade', 'أبطال خارقون', /\bblade\b(?:\s+ii|\s+2|\s+trinity|\s+3|\s*\(?\d{4}|\s*$)/i],
    ['hellboy', 'سلسلة هيل بوي', 'Hellboy', 'أبطال خارقون', /\bhellboy\b/i],
    ['fantastic4', 'الأربعة المذهلون', 'Fantastic Four', 'أبطال خارقون', /\bfantastic\s*(?:4|four)\b/i],

    // Action & Spy Franchises
    ['fast_furious', 'سلسلة السرعة والغضب', 'Fast & Furious', 'أكشن وحركة', /\bfast\s*(?:&|and|x|\d)\b|\bfurious\s*\d|\bhobbs\s*(?:&|and)\s*shaw\b|\btokyo drift\b|\bf9\b/i],
    ['john_wick', 'سلسلة جون ويك', 'John Wick', 'أكشن وحركة', /\bjohn\s*wick\b|\bballerina\b.*wick/i],
    ['mission_impossible', 'سلسلة مهمة مستحيلة', 'Mission: Impossible', 'أكشن وحركة', /\bmission[\s:]*impossible\b/i],
    ['james_bond', 'سلسلة جيمس بوند 007', 'James Bond 007', 'أكشن وحركة', /\b007\b|\bjames bond\b|\bskyfall\b|\bspectre\b|\bcasino royale\b|\bquantum of solace\b|\bno time to die\b|\bgoldeneye\b|\bdie another day\b|\btomorrow never dies\b|\bthe world is not enough\b|\bgoldfinger\b|\bdr\.?\s*no\b|\bfrom russia with love\b|\bthunderball\b/i],
    ['bourne', 'سلسلة جيسون بورن', 'Jason Bourne', 'أكشن وحركة', /\bbourne\b(?:\s+identity|\s+supremacy|\s+ultimatum|\s+legacy|\s*$|\s*\()|\bjason bourne\b/i],
    ['die_hard', 'سلسلة موت قاسي', 'Die Hard', 'أكشن وحركة', /\bdie\s*hard\b/i],
    ['rambo', 'سلسلة رامبو', 'Rambo', 'أكشن وحركة', /\brambo\b|\bfirst blood\b/i],
    ['rocky_creed', 'سلسلة روكي وكريد', 'Rocky & Creed', 'أكشن وحركة', /\brocky\b(?:\s+[i1-6v]|\s+balboa|\s*\(|\s*$)|\bcreed\b(?:\s+[i1-3v]|\s*\(|\s*$)/i],
    ['equalizer', 'سلسلة المعادل', 'The Equalizer', 'أكشن وحركة', /\bthe\s*equalizer\b|\bequalizer\s*\d/i],
    ['taken', 'سلسلة تيكن', 'Taken', 'أكشن وحركة', /^taken(?:\s*[23]|\s*\(|\s*$)/i],
    ['bad_boys', 'سلسلة باد بويز', 'Bad Boys', 'أكشن وحركة', /\bbad\s*boys\b/i],
    ['rush_hour', 'سلسلة ساعة الذروة', 'Rush Hour', 'أكشن وحركة', /\brush\s*hour\b/i],
    ['expendables', 'سلسلة المرتزقة', 'The Expendables', 'أكشن وحركة', /\bexpendables\b|\bexpend4bles\b/i],
    ['kingsman', 'سلسلة كينغزمان', 'Kingsman', 'أكشن وحركة', /\bkingsman\b|\bthe king'?s man\b/i],
    ['transporter', 'سلسلة الناقل', 'The Transporter', 'أكشن وحركة', /\btransporter\b/i],
    ['ip_man', 'سلسلة إيب مان', 'Ip Man', 'أكشن وحركة', /\bip\s*man\b/i],
    ['mad_max', 'سلسلة ماد ماكس', 'Mad Max', 'أكشن وحركة', /\bmad\s*max\b|\bfuriosa\b/i],
    ['lethal_weapon', 'سلسلة السلاح القاتل', 'Lethal Weapon', 'أكشن وحركة', /\blethal\s*weapon\b/i],
    ['jack_reacher', 'سلسلة جاك ريتشر', 'Jack Reacher', 'أكشن وحركة', /\bjack\s*reacher\b/i],
    ['extraction', 'سلسلة إكستراكشن', 'Extraction', 'أكشن وحركة', /^extraction(?:\s*2|\s*\(|\s*$)/i],
    ['mechanic', 'سلسلة الميكانيكي', 'The Mechanic', 'أكشن وحركة', /\bthe\s*mechanic\b|\bmechanic\s*:\s*resurrection\b/i],
    ['undisputed', 'سلسلة بويكا · بلا منازع', 'Undisputed / Boyka', 'أكشن وحركة', /\bundisputed\b|\bboyka\b/i],
    ['olympus_fallen', 'سلسلة سقوط البيت الأبيض', 'Has Fallen', 'أكشن وحركة', /\b(?:olympus|london|angel)\s+has\s+fallen\b/i],
    ['beverly_hills_cop', 'سلسلة شرطي بيفرلي هيلز', 'Beverly Hills Cop', 'أكشن وحركة', /\bbeverly\s*hills\s*cop\b/i],
    ['top_gun', 'سلسلة توب غان', 'Top Gun', 'أكشن وحركة', /\btop\s*gun\b/i],
    ['gladiator', 'سلسلة غلادييتر', 'Gladiator', 'أكشن وحركة', /\bgladiator\b/i],

    // Sci-Fi & Fantasy Epics
    ['harry_potter', 'سلسلة هاري بوتر والوحوش المذهلة', 'Harry Potter', 'فانتازيا وخيال علمي', /\bharry\s*potter\b|\bfantastic\s*beasts\b/i],
    ['lotr_hobbit', 'سيد الخواتم والهوبيت', 'Lord of the Rings & Hobbit', 'فانتازيا وخيال علمي', /\blord of the rings\b|\bthe hobbit\b/i],
    ['star_wars', 'سلسلة حرب النجوم', 'Star Wars', 'فانتازيا وخيال علمي', /\bstar\s*wars\b|\brogue one\b|\bsolo\s*:\s*a star wars\b/i],
    ['pirates', 'قراصنة الكاريبي', 'Pirates of the Caribbean', 'فانتازيا وخيال علمي', /\bpirates of the caribbean\b/i],
    ['jurassic', 'سلسلة الحديقة الجوراسية', 'Jurassic Park & World', 'فانتازيا وخيال علمي', /\bjurassic\s*(?:park|world)\b/i],
    ['transformers', 'سلسلة المتحولون', 'Transformers', 'فانتازيا وخيال علمي', /\btransformers\b|\bbumblebee\b/i],
    ['matrix', 'سلسلة ماتريكس', 'The Matrix', 'فانتازيا وخيال علمي', /\bthe\s*matrix\b|\bmatrix\s*(?:reloaded|revolutions|resurrections)\b/i],
    ['terminator', 'سلسلة المبيد · تيرميناتور', 'Terminator', 'فانتازيا وخيال علمي', /\bterminator\b/i],
    ['avatar', 'سلسلة أفاتار', 'Avatar', 'فانتازيا وخيال علمي', /^avatar(?:\s*:|\s+the\s+way|\s+fire|\s+\d|\s*\(|\s*$)/i],
    ['dune', 'سلسلة كثيب · دون', 'Dune', 'فانتازيا وخيال علمي', /^dune(?:\s*:|\s+part|\s+2|\s*\(|\s*$)/i],
    ['planet_apes', 'سلسلة كوكب القردة', 'Planet of the Apes', 'فانتازيا وخيال علمي', /\bplanet of the apes\b/i],
    ['indiana_jones', 'سلسلة إنديانا جونز', 'Indiana Jones', 'فانتازيا وخيال علمي', /\bindiana\s*jones\b|\braiders of the lost ark\b/i],
    ['mummy', 'سلسلة المومياء', 'The Mummy', 'فانتازيا وخيال علمي', /\bthe\s*mummy\b/i],
    ['narnia', 'سجلات نارنيا', 'Chronicles of Narnia', 'فانتازيا وخيال علمي', /\bnarnia\b/i],
    ['hunger_games', 'سلسلة مباريات الجوع', 'The Hunger Games', 'فانتازيا وخيال علمي', /\bhunger\s*games\b/i],
    ['maze_runner', 'سلسلة عدّاء المتاهة', 'The Maze Runner', 'فانتازيا وخيال علمي', /\bmaze\s*runner\b|\bscorch\s*trials\b|\bdeath\s*cure\b/i],
    ['twilight', 'سلسلة توايلايت · الشفق', 'Twilight Saga', 'فانتازيا وخيال علمي', /\btwilight\b|\bnew moon\b|\beclipse\b|\bbreaking dawn\b/i],
    ['divergent', 'سلسلة دايفرجنت', 'Divergent', 'فانتازيا وخيال علمي', /\bdivergent\b|\binsurgent\b|\ballegiant\b/i],
    ['men_in_black', 'سلسلة رجال بالأسود', 'Men in Black', 'فانتازيا وخيال علمي', /\bmen\s*in\s*black\b|\bmib\b/i],
    ['back_future', 'سلسلة العودة إلى المستقبل', 'Back to the Future', 'فانتازيا وخيال علمي', /\bback to the future\b/i],
    ['star_trek', 'سلسلة ستار تريك', 'Star Trek', 'فانتازيا وخيال علمي', /\bstar\s*trek\b/i],
    ['alien_predator', 'سلسلة إيليان وبريداتور', 'Alien & Predator', 'فانتازيا وخيال علمي', /\balien\b(?:\s*:|\s+vs|\s+covenant|\s+romulus|\s+resurrection|\s+3|\s*\(|\s*$)|\baliens\b|\bprometheus\b|\bpredator\b|\bprey\b/i],
    ['godzilla_kong', 'عالم الوحوش · غودزيلا وكونغ', 'Godzilla & Kong', 'فانتازيا وخيال علمي', /\bgodzilla\b|\bkong\s*:\s*skull\b|\bking\s*kong\b/i],
    ['jumanji', 'سلسلة جومانجي', 'Jumanji', 'فانتازيا وخيال علمي', /\bjumanji\b/i],
    ['national_treasure', 'سلسلة الكنز الوطني', 'National Treasure', 'فانتازيا وخيال علمي', /\bnational\s*treasure\b/i],
    ['riddick', 'سلسلة ريديك', 'Riddick', 'فانتازيا وخيال علمي', /\briddick\b|\bpitch\s*black\b/i],
    ['underworld', 'سلسلة العالم السفلي', 'Underworld', 'فانتازيا وخيال علمي', /\bunderworld\b/i],
    ['resident_evil', 'سلسلة الشر المقيم', 'Resident Evil', 'فانتازيا وخيال علمي', /\bresident\s*evil\b/i],
    ['blade_runner', 'سلسلة بليد رانر', 'Blade Runner', 'فانتازيا وخيال علمي', /\bblade\s*runner\b/i],
    ['tron', 'سلسلة ترون', 'Tron', 'فانتازيا وخيال علمي', /\btron\b(?:\s*:|\s+legacy|\s+ares|\s*\(|\s*$)/i],
    ['ghostbusters', 'سلسلة صائدو الأشباح', 'Ghostbusters', 'فانتازيا وخيال علمي', /\bghostbusters\b/i],

    // Horror & Thriller Franchises
    ['conjuring', 'عالم ذا كونجورينج وأنابيل', 'The Conjuring Universe', 'رعب وإثارة', /\bconjuring\b|\bannabelle\b|\bthe\s*nun\b|\bcurse of la llorona\b/i],
    ['saw', 'سلسلة سو · المنشار', 'Saw', 'رعب وإثارة', /^saw(?:\s+[ivx\d]|\s*:|\s*\(|\s*$)|\bjigsaw\b|\bspiral\b.*saw/i],
    ['scream', 'سلسلة الصرخة · سكريم', 'Scream', 'رعب وإثارة', /^scream(?:\s+[ivx\d]|\s*\(|\s*$)/i],
    ['insidious', 'سلسلة إنسيديوس', 'Insidious', 'رعب وإثارة', /\binsidious\b/i],
    ['final_dest', 'سلسلة الوجهة النهائية', 'Final Destination', 'رعب وإثارة', /\bfinal\s*destination\b/i],
    ['halloween', 'سلسلة هالوين', 'Halloween', 'رعب وإثارة', /^halloween(?:\s+[ivx\d]|\s+kills|\s+ends|\s+resurrection|\s+h20|\s*\(|\s*$)/i],
    ['quiet_place', 'سلسلة مكان هادئ', 'A Quiet Place', 'رعب وإثارة', /\bquiet\s*place\b/i],
    ['it_horror', 'سلسلة إت · المهرج', 'IT', 'رعب وإثارة', /^it(?:\s+chapter|\s*\(2017|\s*\(2019|\s*\(1990)/i],
    ['paranormal', 'سلسلة نشاط خارق', 'Paranormal Activity', 'رعب وإثارة', /\bparanormal\s*activity\b/i],
    ['evil_dead', 'سلسلة إيفل ديد', 'Evil Dead', 'رعب وإثارة', /\bevil\s*dead\b|\barmy of darkness\b/i],
    ['purge', 'سلسلة التطهير', 'The Purge', 'رعب وإثارة', /\bthe\s*purge\b|\bforever\s*purge\b|\bfirst\s*purge\b/i],
    ['chucky', 'سلسلة تشاكي · دمية قاتلة', 'Chucky / Child\'s Play', 'رعب وإثارة', /\bchild'?s\s*play\b|\bchucky\b/i],
    ['smile', 'سلسلة سمايل', 'Smile', 'رعب وإثارة', /^smile(?:\s*2|\s*\(|\s*$)/i],
    ['terrifier', 'سلسلة تيريفاير', 'Terrifier', 'رعب وإثارة', /\bterrifier\b/i],
    ['hannibal', 'سلسلة هانيبال وصمت الحملان', 'Hannibal Lecter', 'رعب وإثارة', /\bsilence of the lambs\b|\bhannibal\b|\bred\s*dragon\b/i],
    ['friday13', 'سلسلة الجمعة الثالث عشر', 'Friday the 13th', 'رعب وإثارة', /\bfriday the 13th\b/i],
    ['nightmare_elm', 'كابوس في شارع إلم', 'A Nightmare on Elm Street', 'رعب وإثارة', /\bnightmare on elm street\b/i],
    ['texas_chainsaw', 'مجزرة منشار تكساس', 'Texas Chainsaw Massacre', 'رعب وإثارة', /\btexas\s*chainsaw\b/i],

    // Crime, Mystery & Comedy Classics
    ['godfather', 'ثلاثية العراب', 'The Godfather', 'جريمة وكوميديا', /\bthe\s*godfather\b/i],
    ['oceans', 'سلسلة أوشنز', 'Ocean\'s Trilogy', 'جريمة وكوميديا', /\bocean'?s\s*(?:eleven|twelve|thirteen|8|11|12|13)\b/i],
    ['now_you_see_me', 'سلسلة الآن تراني', 'Now You See Me', 'جريمة وكوميديا', /\bnow you see me\b/i],
    ['sherlock', 'سلسلة شيرلوك هولمز', 'Sherlock Holmes', 'جريمة وكوميديا', /\bsherlock\s*holmes\b|\benola\s*holmes\b/i],
    ['knives_out', 'سلسلة نايفز أوت', 'Knives Out', 'جريمة وكوميديا', /\bknives\s*out\b|\bglass\s*onion\b/i],
    ['hangover', 'سلسلة ذا هانغوفر', 'The Hangover', 'جريمة وكوميديا', /\bthe\s*hangover\b/i],
    ['home_alone', 'سلسلة وحدي في المنزل', 'Home Alone', 'جريمة وكوميديا', /\bhome\s*alone\b/i],
    ['karate_kid', 'سلسلة فتى الكاراتيه', 'The Karate Kid', 'جريمة وكوميديا', /\bkarate\s*kid\b/i],
    ['american_pie', 'سلسلة أمريكان باي', 'American Pie', 'جريمة وكوميديا', /\bamerican\s*pie\b|\bamerican\s*wedding\b|\bamerican\s*reunion\b/i],
    ['scary_movie', 'سلسلة فيلم مخيف', 'Scary Movie', 'جريمة وكوميديا', /\bscary\s*movie\b/i],
    ['paddington', 'سلسلة بادينغتون', 'Paddington', 'جريمة وكوميديا', /\bpaddington\b/i],
    ['sonic', 'سلسلة سونيك القنفذ', 'Sonic the Hedgehog', 'جريمة وكوميديا', /\bsonic\s*the\s*hedgehog\b/i],

    // Animation & Family Franchises
    ['toy_story', 'سلسلة حكاية لعبة', 'Toy Story', 'أنيميشن وعائلة', /\btoy\s*story\b|\blightyear\b/i],
    ['shrek', 'سلسلة شريك والقط ذو الحذاء', 'Shrek & Puss in Boots', 'أنيميشن وعائلة', /\bshrek\b|\bpuss in boots\b/i],
    ['ice_age', 'سلسلة العصر الجليدي', 'Ice Age', 'أنيميشن وعائلة', /\bice\s*age\b/i],
    ['kung_fu_panda', 'سلسلة كونغ فو باندا', 'Kung Fu Panda', 'أنيميشن وعائلة', /\bkung\s*fu\s*panda\b/i],
    ['minions', 'أنا الحقير والمينيونز', 'Despicable Me & Minions', 'أنيميشن وعائلة', /\bdespicable\s*me\b|\bminions\b/i],
    ['madagascar', 'سلسلة مدغشقر', 'Madagascar', 'أنيميشن وعائلة', /\bmadagascar\b|\bpenguins of madagascar\b/i],
    ['cars', 'سلسلة سيارات · كارز', 'Cars', 'أنيميشن وعائلة', /^cars(?:\s*[23]|\s*\(|\s*$)/i],
    ['frozen', 'سلسلة فروزن · ملكة الثلج', 'Frozen', 'أنيميشن وعائلة', /^frozen(?:\s*[2ii]|\s*\(|\s*$)/i],
    ['httyd', 'كيف تدرّب تنينك', 'How to Train Your Dragon', 'أنيميشن وعائلة', /\bhow to train your dragon\b/i],
    ['nemo_dory', 'البحث عن نيمو ودوري', 'Finding Nemo & Dory', 'أنيميشن وعائلة', /\bfinding\s*(?:nemo|dory)\b/i],
    ['incredibles', 'سلسلة الخارقون', 'The Incredibles', 'أنيميشن وعائلة', /\bincredibles\b/i],
    ['monsters', 'شركة المرعبين المحدودة', 'Monsters Inc.', 'أنيميشن وعائلة', /\bmonsters,?\s*(?:inc|university)\b/i],
    ['hotel_transylvania', 'فندق ترانسيلفانيا', 'Hotel Transylvania', 'أنيميشن وعائلة', /\bhotel\s*transylvania\b/i],
    ['inside_out', 'سلسلة قلباً وقالباً', 'Inside Out', 'أنيميشن وعائلة', /\binside\s*out\b/i],
    ['croods', 'سلسلة آل كرودز', 'The Croods', 'أنيميشن وعائلة', /\bthe\s*croods\b/i],
    ['lion_king', 'سلسلة الأسد الملك', 'The Lion King', 'أنيميشن وعائلة', /\blion\s*king\b|\bmufasa\b/i],
    ['boss_baby', 'سلسلة الطفل الزعيم', 'The Boss Baby', 'أنيميشن وعائلة', /\bboss\s*baby\b/i],
    ['secret_pets', 'الحياة السرية للحيوانات', 'Secret Life of Pets', 'أنيميشن وعائلة', /\bsecret life of pets\b/i],
    ['moana', 'سلسلة موانا', 'Moana', 'أنيميشن وعائلة', /^moana(?:\s*2|\s*\(|\s*$)/i],
    ['zootopia', 'سلسلة زوتوبيا', 'Zootopia', 'أنيميشن وعائلة', /\bzootopia\b/i],
    ['sing', 'سلسلة سينغ', 'Sing', 'أنيميشن وعائلة', /^sing(?:\s*2|\s*\(|\s*$)/i],
    ['trolls', 'سلسلة ترولز', 'Trolls', 'أنيميشن وعائلة', /^trolls(?:\s+world|\s+band|\s*\(|\s*$)/i],
    ['smurfs', 'سلسلة السنافر', 'The Smurfs', 'أنيميشن وعائلة', /\bsmurfs\b/i],
  ];

  // IMDb / TMDb Top 250 Greatest Movies of All Time (Ranked #1 .. #250)
  const TOP250_LIST = [
    "The Shawshank Redemption","The Godfather","The Dark Knight","The Godfather Part II","12 Angry Men",
    "Schindler's List","The Lord of the Rings: The Return of the King","Pulp Fiction","The Lord of the Rings: The Fellowship of the Ring","The Good, the Bad and the Ugly",
    "Forrest Gump","The Lord of the Rings: The Two Towers","Fight Club","Inception","Star Wars: Episode V - The Empire Strikes Back",
    "The Matrix","Goodfellas","One Flew Over the Cuckoo's Nest","Interstellar","Se7en",
    "It's a Wonderful Life","Seven Samurai","The Silence of the Lambs","Saving Private Ryan","City of God",
    "Life Is Beautiful","The Green Mile","Terminator 2: Judgment Day","Star Wars","Back to the Future",
    "Spirited Away","The Pianist","Gladiator","Parasite","Psycho",
    "The Lion King","Grave of the Fireflies","The Departed","Whiplash","Haraki",
    "The Prestige","American History X","Leon: The Professional","Spider-Man: Across the Spider-Verse","Cinema Paradiso",
    "Casablanca","The Intouchables","The Usual Suspects","Alien","Modern Times",
    "Rear Window","Django Unchained","Once Upon a Time in the West","City Lights","Apocalypse Now",
    "Memento","Dune: Part Two","Raiders of the Lost Ark","WALL-E","The Lives of Others",
    "Sunset Boulevard","Paths of Glory","Avengers: Infinity War","The Shining","The Great Dictator",
    "Witness for the Prosecution","Spider-Man: Into the Spider-Verse","Aliens","Inglourious Basterds","The Dark Knight Rises",
    "American Beauty","Dr. Strangelove","Oldboy","Coco","Amadeus",
    "Toy Story","The Boat","Braveheart","Avengers: Endgame","Joker",
    "Princess Mononoke","Good Will Hunting","Your Name","Once Upon a Time in America","High and Low",
    "3 Idiots","Singin' in the Rain","Capernaum","Requiem for a Dream","Come and See",
    "Toy Story 3","Star Wars: Episode VI - Return of the Jedi","Eternal Sunshine of the Spotless Mind","The Hunt","2001: A Space Odyssey",
    "Reservoir Dogs","Ikiru","Lawrence of Arabia","The Apartment","North by Northwest",
    "Citizen Kane","M","Double Indemnity","Scarface","Vertigo",
    "Full Metal Jacket","Amelie","A Clockwork Orange","Heat","Up",
    "To Kill a Mockingbird","The Sting","A Separation","Incendies","Die Hard",
    "Indiana Jones and the Last Crusade","Metropolis","Like Stars on Earth","Snatch","Bicycle Thieves",
    "1917","Oppenheimer","Hamilton","Downfall","Dangal",
    "For a Few Dollars More","Batman Begins","The Kid","Some Like It Hot","The Father",
    "All About Eve","The Wolf of Wall Street","Green Book","Judgment at Nuremberg","Ran",
    "Casino","The Truman Show","There Will Be Blood","Pan's Labyrinth","Unforgiven",
    "The Sixth Sense","Shutter Island","A Beautiful Mind","Jurassic Park","Yojimbo",
    "The Treasure of the Sierra Madre","Monty Python and the Holy Grail","The Great Escape","No Country for Old Men","Spider-Man: No Way Home",
    "Kill Bill: Vol. 1","The Thing","Finding Nemo","The Elephant Man","Chinatown",
    "Raging Bull","V for Vendetta","Gone with the Wind","Lock, Stock and Two Smoking Barrels","Inside Out",
    "Dial M for Murder","The Secret in Their Eyes","Howl's Moving Castle","Three Billboards Outside Ebbing, Missouri","Trainspotting",
    "The Bridge on the River Kwai","Prisoners","Fargo","Warrior","Gran Torino",
    "My Neighbor Totoro","Catch Me If You Can","Million Dollar Baby","Children of Heaven","Blade Runner",
    "The Gold Rush","Before Sunrise","12 Years a Slave","Klaus","Harry Potter and the Deathly Hallows: Part 2",
    "On the Waterfront","Ben-Hur","Gone Girl","The Grand Budapest Hotel","Wild Strawberries",
    "The General","The Third Man","In the Name of the Father","The Deer Hunter","Barry Lyndon",
    "Hacksaw Ridge","The Wages of Fear","Memories of Murder","Sherlock Jr.","Wild Tales",
    "Mr. Smith Goes to Washington","Mad Max: Fury Road","Dead Poets Society","The Seventh Seal","Monsters, Inc.",
    "How to Train Your Dragon","Jaws","Mary and Max","The Big Lebowski","Tokyo Story",
    "The Passion of Joan of Arc","Hotel Rwanda","Ford v Ferrari","Rocky","Platoon",
    "Spotlight","Ratatouille","Logan","Stand by Me","The Terminator",
    "Rush","Network","Into the Wild","Before Sunset","The Wizard of Oz",
    "Groundhog Day","The Best Years of Our Lives","The Exorcist","The Incredibles","To Be or Not to Be",
    "La Haine","Pirates of the Caribbean: The Curse of the Black Pearl","The Battle of Algiers","Grapes of Wrath","Hachi: A Dog's Tale",
    "My Father and My Son","Amores Perros","Rebecca","Cool Hand Luke","The Handmaiden",
    "The 400 Blows","Persona","It Happened One Night","Life of Brian","The Sound of Music",
    "Dances with Wolves","Aladdin","Gandhi","The Help","Beauty and the Beast",
    "Dune","John Wick","The Matrix Reloaded","Avatar","The Godfather Part III"
  ];

  const TOP250_MAP = new Map();
  TOP250_LIST.forEach((t, i) => {
    const k = normTitle(t);
    if(k && !TOP250_MAP.has(k)) TOP250_MAP.set(k, i + 1);
    const shortK = normTitle(t.split(':')[0]);
    if(shortK && shortK.length >= 6 && !TOP250_MAP.has(shortK)) TOP250_MAP.set(shortK, i + 1);
  });

  function dedupeMovies(list){
    const seen = new Set();
    const out = [];
    for(const m of list){
      const k = normTitle(movieName(m)) + '|' + extractYear(m);
      if(seen.has(k)) continue;
      seen.add(k);
      out.push(m);
    }
    return out;
  }

  function buildCollections(allMovies){
    const foreign = (allMovies || []).filter(isForeignMovie);
    const cols = [];
    const usedInCurated = new Set();

    for(const [id, titleAr, titleEn, cat, re] of FRANCHISES){
      const hits = dedupeMovies(foreign.filter(m => re.test(movieName(m))));
      if(hits.length < 2) continue;
      hits.sort((a, b) => (extractYear(a) - extractYear(b)) || (extractPartNum(movieName(a)) - extractPartNum(movieName(b))));
      hits.forEach(m => usedInCurated.add(m));
      const poster = moviePoster(hits[hits.length - 1]) || moviePoster(hits[0]);
      cols.push({ id, titleAr, titleEn, cat, poster, count: hits.length, movies: hits });
    }

    // Automatic sequel grouping for any additional foreign franchise (>= 2 parts)
    const autoBuckets = new Map();
    for(const m of foreign){
      if(usedInCurated.has(m)) continue;
      const raw = movieName(m);
      const base = normTitle(raw)
        .replace(/\b(?:part|chapter|vol|volume|episode)\s*\d+.*$/i, '')
        .replace(/\s+(?:[2-9]|1[0-2]|ii|iii|iv|v|vi)$/, '')
        .trim();
      if(!base || base.length < 5) continue;
      // Only auto-group when at least one title looks like a numbered sequel or colon subtitle
      if(!autoBuckets.has(base)) autoBuckets.set(base, []);
      autoBuckets.get(base).push(m);
    }
    let autoIdx = 0;
    for(const [base, arr] of autoBuckets.entries()){
      const hits = dedupeMovies(arr);
      if(hits.length < 2) continue;
      const hasSequelHint = hits.some(m => /\b(?:2|3|4|5|ii|iii|iv|part\s*\d|chapter\s*\d)\b|:/i.test(movieName(m)));
      if(!hasSequelHint) continue;
      hits.sort((a, b) => (extractYear(a) - extractYear(b)) || (extractPartNum(movieName(a)) - extractPartNum(movieName(b))));
      const niceEn = base.replace(/\b\w/g, c => c.toUpperCase());
      cols.push({
        id: 'auto_' + (++autoIdx),
        titleAr: 'سلسلة ' + niceEn,
        titleEn: niceEn,
        cat: 'سلاسل أخرى',
        poster: moviePoster(hits[hits.length - 1]) || moviePoster(hits[0]),
        count: hits.length,
        movies: hits
      });
    }

    // Sort: curated franchises with most parts first
    cols.sort((a, b) => {
      const aAuto = a.id.startsWith('auto_') ? 1 : 0;
      const bAuto = b.id.startsWith('auto_') ? 1 : 0;
      if(aAuto !== bAuto) return aAuto - bAuto;
      return b.count - a.count;
    });
    return cols;
  }

  function buildTop250(allMovies){
    const foreign = (allMovies || []).filter(isForeignMovie);
    const matched = [];
    const seenRank = new Set();
    for(const m of foreign){
      const nm = movieName(m);
      const k = normTitle(nm);
      let rank = TOP250_MAP.get(k);
      if(!rank && nm.includes(':')){
        rank = TOP250_MAP.get(normTitle(nm.split(':')[0]));
      }
      if(!rank || seenRank.has(rank)) continue;
      seenRank.add(rank);
      matched.push({ rank, movie: m });
    }
    matched.sort((a, b) => a.rank - b.rank);
    return matched;
  }

  W.MTK_COLLECTIONS = {
    CAT_COLLECTIONS: '🎬 سلاسل الأفلام',
    CAT_TOP250: '🏆 أفضل 250 فيلم',
    buildCollections,
    buildTop250,
    isForeignMovie,
    extractYear,
  };
})(window);
