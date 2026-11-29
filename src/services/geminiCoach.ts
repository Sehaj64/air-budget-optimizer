import type { CoachContextPayload, CoachStructuredResponse } from '../types/airBudget';

export function detectLanguage(question: string): 'en' | 'hi' | 'hinglish' {
  const q = question.trim();
  if (/[\u0900-\u097F]/.test(q)) {
    return 'hi';
  }
  const hinglishWords = [
    'kya',
    'main',
    'mein',
    'shaam',
    'subah',
    'khol',
    'sakta',
    'sakti',
    'hoon',
    'hai',
    'kab',
    'kitna',
    'baje',
    'bahar',
    'khidki',
    'karna',
    'chahiye',
    'abhi',
    'aaj',
    'ghar',
    'daud',
    'balcony',
  ];
  const lower = q.toLowerCase();
  const hits = hinglishWords.filter((w) => new RegExp(`\\b${w}\\b`, 'i').test(lower)).length;
  if (hits >= 2 || (/\bkya\b/.test(lower) && /\b(hai|hoon|sakta|sakti)\b/.test(lower))) {
    return 'hinglish';
  }
  return 'en';
}

export function buildDeterministicGroundedReply(
  question: string,
  ctx: CoachContextPayload
): CoachStructuredResponse {
  const lang = detectLanguage(question);
  const lower = question.toLowerCase();
  const topSwaps = ctx.swapOptions.slice(0, 2);

  const highlightedSwaps = topSwaps.map((s) => ({
    activityId: s.activityId,
    suggestedHour: ctx.cleanestWindow.startHour,
    maskAction: s.maskAction,
    estimatedSavingsUg: s.estimatedSavingsUg,
    plainReason: s.plainReason,
  }));

  const groundedNumbersCited = [
    `${ctx.baselineDoseUg} µg baseline`,
    `${ctx.optimizedDoseUg} µg optimized`,
    `-${ctx.savingsPercent}%`,
    ctx.cleanestWindow.label,
    `${ctx.cleanestWindow.avgPm25} µg/m³`,
  ];

  const asksBalconyOrHome =
    /(balcony|khidki|window|vent|khol|purifier|ghar|home|कमरा|खिड़की|hepa|ach)/i.test(lower);
  const asksRunOrOutdoor = /(run|walk|exercise|jog|daud|bahar|outdoor|दौड़|टहल)/i.test(lower);
  const asksMaskOrCommute = /(mask|n95|commute|ride|helmet|bike|scooter|मास्क)/i.test(lower);
  const asksHealthOrCig = /(cig|smoke|health|lungs|bad|danger|सिगरेट|नुकसान|phephde)/i.test(lower);
  const asksSeniorOrAsthma = /(senior|asthma|parent|elder|mummy|papa|dadi|nana|inhaler|breathing|सांस|दमा|बुजुर्ग)/i.test(lower);

  const baseCigs = (ctx.baselineDoseUg / 440).toFixed(1);
  const optCigs = (ctx.optimizedDoseUg / 440).toFixed(1);
  const commuteSwap = ctx.swapOptions.find((s) => /commute|ride|clinic/i.test(s.activityTitle));

  let spokenReply = '';
  let summaryPoints: string[] = [];

  if (lang === 'hi') {
    if (ctx.isAllDaySevere) {
      spokenReply = `आज ${ctx.cityName} में पूरे दिन हवा बेहद खराब है, हर घंटे PM2.5 250 से ऊपर है। खिड़की न खोलें और बाहर दौड़ने के बजाय घर के अंदर ही व्यायाम करें, इससे आपकी रोज़ की खपत ${ctx.baselineDoseUg} से घटकर ${ctx.optimizedDoseUg} माइक्रोग्राम रह जाएगी।`;
    } else if (asksSeniorOrAsthma) {
      spokenReply = `बुजुर्गों और अस्थमा में सुबह और शाम ${ctx.peakHour.label} (${ctx.peakHour.pm25} µg/m³) पर बाहर न निकलें और इनहेलर पास रखें। धूप वाले ${ctx.cleanestWindow.label} (${ctx.cleanestWindow.avgPm25} µg/m³) समय में सैर या क्लिनिक जाएं, इससे दैनिक लोड ${ctx.baselineDoseUg} से घटकर ${ctx.optimizedDoseUg} माइक्रोग्राम रह जाता है।`;
    } else if (asksHealthOrCig) {
      spokenReply = `${ctx.cityName} में बिना बदलाव के ${ctx.baselineDoseUg} माइक्रोग्राम PM2.5 लगभग ${baseCigs} सिगरेट के धुएं के बराबर है। स्मार्ट बदलाव से यह घटकर ${ctx.optimizedDoseUg} माइक्रोग्राम (~${optCigs} सिगरेट) रह जाता है।`;
    } else if (asksMaskOrCommute && commuteSwap) {
      spokenReply = `सफर के दौरान N95 मास्क पहनने से आपके रास्ते की खपत घटती है और ${commuteSwap.estimatedSavingsUg} माइक्रोग्राम की बचत होती है। कुल मिलाकर आपका दैनिक बजट ${ctx.baselineDoseUg} से ${ctx.optimizedDoseUg} माइक्रोग्राम तक आ जाता है।`;
    } else if (asksBalconyOrHome) {
      spokenReply = `शाम ${ctx.peakHour.label} के आसपास प्रदूषण ${ctx.peakHour.pm25} तक बढ़ता है, इसलिए शाम को बालकनी बंद रखें। ताज़ी हवा के लिए सिर्फ ${ctx.homeVentWindowLabel} के बीच 30 मिनट खिड़की खोलें, जब बाहर PM2.5 करीब ${ctx.cleanestWindow.avgPm25} रहता है।`;
    } else {
      spokenReply = `${ctx.cityName} में आज सबसे साफ समय ${ctx.cleanestWindow.label} है। स्मार्ट बदलाव अपनाने से आपका दैनिक एयर बजट ${ctx.baselineDoseUg} से घटकर ${ctx.optimizedDoseUg} माइक्रोग्राम (${ctx.savingsPercent}% बचत) हो जाता है।`;
    }
    summaryPoints = [
      `सबसे साफ समय: ${ctx.cleanestWindow.label} (${ctx.cleanestWindow.avgPm25} µg/m³)`,
      `अनुमानित बचत: ${ctx.savingsUg} µg (−${ctx.savingsPercent}%) · ~${baseCigs} → ${optCigs} cig eq.`,
    ];
  } else if (lang === 'hinglish') {
    if (ctx.isAllDaySevere) {
      spokenReply = `Aaj ${ctx.cityName} mein har ghante PM2.5 250 se upar hai, isliye shaam ya subah balcony mat kholiye. Outdoor workout ko indoor shift karne se aapka daily intake ${ctx.baselineDoseUg} µg se ghatkar ${ctx.optimizedDoseUg} µg (${ctx.savingsPercent}% kam) ho jayega.`;
    } else if (asksHealthOrCig) {
      spokenReply = `Aaj ${ctx.cityName} mein ${ctx.baselineDoseUg} µg PM2.5 approx ${baseCigs} cigarettes jitna load deta hai. Smart swaps apply karne par yeh ${ctx.optimizedDoseUg} µg (~${optCigs} cigarettes) par aa jata hai.`;
    } else if (asksSeniorOrAsthma) {
      spokenReply = `Asthma ya senior parents ke liye subah thand aur shaam ${ctx.peakHour.label} peak (${ctx.peakHour.pm25} µg/m³) mein bahar jana avoid karein. Walk aur clinic visit ko ${ctx.cleanestWindow.label} (${ctx.cleanestWindow.avgPm25} µg/m³) par shift karne aur khidki band rakhne se load ${ctx.baselineDoseUg} µg se ${ctx.optimizedDoseUg} µg ho jata hai.`;
    } else if (asksMaskOrCommute && commuteSwap) {
      spokenReply = `Commute par well-fitted N95 mask lagane se aap ${commuteSwap.estimatedSavingsUg} µg bacha sakte hain. Isse aapka daily total ${ctx.baselineDoseUg} µg se ${ctx.optimizedDoseUg} µg (${ctx.savingsPercent}% kam) ho jayega.`;
    } else if (asksBalconyOrHome) {
      spokenReply = `Shaam ${ctx.peakHour.label} par pollution ${ctx.peakHour.pm25} µg/m³ tak peak karta hai, isliye shaam ko balcony band rakhein. Aaj ghar ventilate karne ka sabse safe window ${ctx.homeVentWindowLabel} hai, jab bahar PM2.5 sirf ${ctx.cleanestWindow.avgPm25} µg/m³ rahega.`;
    } else if (asksRunOrOutdoor) {
      spokenReply = `Aaj outdoor run ya walk ke liye sabse clean window ${ctx.cleanestWindow.label} hai (${ctx.cleanestWindow.avgPm25} µg/m³). Peak hour se shift karne par aapka dose ${ctx.baselineDoseUg} µg se ${ctx.optimizedDoseUg} µg tak aa sakta hai.`;
    } else {
      spokenReply = `${ctx.cityName} mein aaj aapka baseline intake ${ctx.baselineDoseUg} µg hai. Cleanest window ${ctx.cleanestWindow.label} use karke aur N95 pehen kar aap ${ctx.savingsUg} µg (${ctx.savingsPercent}%) bacha sakte hain.`;
    }
    summaryPoints = [
      `Cleanest window: ${ctx.cleanestWindow.label} (${ctx.cleanestWindow.avgPm25} µg/m³)`,
      `Evening peak: ${ctx.peakHour.label} (${ctx.peakHour.pm25} µg/m³) — windows band rakhein`,
      `Total savings: ${ctx.baselineDoseUg} µg → ${ctx.optimizedDoseUg} µg (−${ctx.savingsPercent}% · ~${baseCigs} → ${optCigs} cig eq.)`,
    ];
  } else {
    if (ctx.isAllDaySevere) {
      spokenReply = `Today is an all-day severe smog episode in ${ctx.cityName} with PM2.5 above 250 µg/m³ every hour. Skip outdoor rescheduling, move exercise indoors, and seal windows to cut intake from ${ctx.baselineDoseUg} µg to ${ctx.optimizedDoseUg} µg (−${ctx.savingsPercent}%).`;
    } else if (asksHealthOrCig) {
      spokenReply = `At ${ctx.baselineDoseUg} µg, your unoptimized day in ${ctx.cityName} equals roughly ${baseCigs} cigarettes of PM2.5 exposure. Applying your swaps drops it to ${ctx.optimizedDoseUg} µg (~${optCigs} cigarettes), saving ${ctx.savingsUg} µg.`;
    } else if (asksSeniorOrAsthma) {
      spokenReply = `For seniors with asthma in ${ctx.cityName}, keep windows sealed before the ${ctx.peakHour.label} peak (${ctx.peakHour.pm25} µg/m³), skip dry sweeping/incense, and keep a reliever inhaler handy. Moving walks and clinic visits to the warmer ${ctx.cleanestWindow.label} window (${ctx.cleanestWindow.avgPm25} µg/m³) drops daily exposure from ${ctx.baselineDoseUg} µg to ${ctx.optimizedDoseUg} µg (−${ctx.savingsPercent}%).`;
    } else if (asksMaskOrCommute && commuteSwap) {
      spokenReply = `Adding a well-fitted N95 mask on your commute cuts ${commuteSwap.estimatedSavingsUg} µg alone (a 75% particle filter factor). Combined with timing shifts, your day drops from ${ctx.baselineDoseUg} µg to ${ctx.optimizedDoseUg} µg.`;
    } else if (asksBalconyOrHome) {
      spokenReply = `Avoid opening balcony doors near the ${ctx.peakHour.label} peak (${ctx.peakHour.pm25} µg/m³). Instead, cross-ventilate for 30 minutes during ${ctx.homeVentWindowLabel} (${ctx.cleanestWindow.avgPm25} µg/m³), then seal up with ${ctx.purifierSummary}.`;
    } else if (asksRunOrOutdoor) {
      spokenReply = `Your safest outdoor exercise window in ${ctx.cityName} today is ${ctx.cleanestWindow.label} (${ctx.cleanestWindow.avgPm25} µg/m³) when midday dispersion clears trapped smog. That shift helps bring your daily total from ${ctx.baselineDoseUg} µg down to ${ctx.optimizedDoseUg} µg.`;
    } else {
      spokenReply = `Your ${ctx.personaName} baseline in ${ctx.cityName} is ${ctx.baselineDoseUg} µg against a ${ctx.dailyBudgetTargetUg} µg budget. Applying the top swaps centered on the ${ctx.cleanestWindow.label} window cuts exposure by ${ctx.savingsPercent}% down to ${ctx.optimizedDoseUg} µg.`;
    }
    summaryPoints = [
      `Cleanest outdoor/vent window: ${ctx.cleanestWindow.label} (${ctx.cleanestWindow.avgPm25} µg/m³)`,
      `Daily dose impact: ${ctx.baselineDoseUg} µg → ${ctx.optimizedDoseUg} µg (−${ctx.savingsPercent}% · ~${baseCigs} → ${optCigs} cig eq.)`,
    ];
  }

  return {
    language: lang,
    spokenReply,
    summaryPoints,
    highlightedSwaps,
    groundedNumbersCited,
    source: 'deterministic-grounded',
  };
}

