/**
 * Example topics shown under "What's your video about?". Each one follows the same
 * pattern: subject + audience/tone + the points to cover + how to end. Short videos
 * get a single idea; longer ones get three points.
 */
export interface TopicExample {label: string; duration: number; text: string}

export const TOPIC_EXAMPLES: TopicExample[] = [
  {label: "আম", duration: 60,
   text: "আম নিয়ে ভিডিও। সাধারণ মানুষের জন্য, সহজ ভাষায়। এই কথাগুলো থাকবে: রাজশাহীর আম কেন বিখ্যাত, আমে কী কী ভিটামিন আছে, কেমিক্যাল দেওয়া আম কীভাবে চিনবেন। শেষে বলবে: মৌসুমের আম খান।"},
  {label: "বজ্রপাতে নিরাপদ থাকা", duration: 30,
   text: "বজ্রপাতের সময় নিরাপদ থাকার উপায় নিয়ে ভিডিও। গ্রামের সাধারণ মানুষের জন্য, সহজ ভাষায়। এই কথাগুলো থাকবে: খোলা মাঠে থাকা কেন বিপদ, গাছের নিচে কেন দাঁড়াবেন না, ঘরে থাকলে কী করবেন। শেষে বলবে: আকাশে মেঘ ডাকলেই পাকা ঘরে চলে যান।"},
  {label: "সুন্দরবন", duration: 60,
   text: "সুন্দরবন নিয়ে ভিডিও। তরুণদের জন্য, কৌতূহল জাগানো ভঙ্গিতে। এই কথাগুলো থাকবে: এটা পৃথিবীর সবচেয়ে বড় ম্যানগ্রোভ বন, রয়েল বেঙ্গল টাইগারের বাড়ি, ঘূর্ণিঝড় থেকে উপকূলকে রক্ষা করে। শেষে বলবে: সুন্দরবনে প্লাস্টিক ফেলবেন না।"},
  {label: "পরীক্ষার আগে ঘুম", duration: 30,
   text: "পরীক্ষার আগের রাতে জেগে পড়া কেন ভালো না, তা নিয়ে ভিডিও। ছাত্রছাত্রীদের জন্য, বন্ধুর মতো ভঙ্গিতে। এই কথাগুলো থাকবে: ঘুমের সময় মস্তিষ্ক পড়া মনে রাখে, কম ঘুমে মনোযোগ কমে যায়, পরীক্ষার আগে কতটা ঘুমানো উচিত। শেষে বলবে: আজ রাতে ভালো করে ঘুমান।"},
  {label: "অল্প টাকা জমানো", duration: 30,
   text: "প্রতি মাসে অল্প টাকা জমানোর সহজ উপায় নিয়ে ভিডিও। চাকরি শুরু করা তরুণদের জন্য, সহজ ভাষায়। এই কথাগুলো থাকবে: বেতন পেয়েই আগে সঞ্চয় আলাদা করা, ছোট ছোট খরচের হিসাব রাখা, জরুরি অবস্থার জন্য আলাদা টাকা রাখা। শেষে বলবে: আজ থেকেই শুরু করুন, পরিমাণ যত ছোটই হোক।"},
  {label: "পিঁপড়ার শক্তি", duration: 15,
   text: "পিঁপড়া নিজের ওজনের অনেক গুণ ভারী জিনিস তুলতে পারে। কীভাবে পারে, সেটা একটা মজার তথ্য হিসেবে সহজ ভাষায় বলো।"},
  {label: "Why do we dream?", duration: 30,
   text: "Why do we dream? For curious teenagers, in a light and friendly tone. Cover: what the brain does during REM sleep, and two popular theories about why we dream. End with: dreams are still a mystery scientists are working to solve."},
];
