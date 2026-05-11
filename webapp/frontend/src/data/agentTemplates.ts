export interface AgentTemplate {
  id: string;
  title: string;
  description: string;
  prompt: string;
  category: AgentTemplateCategory;
}

export type AgentTemplateCategory = 'IR Research' | 'Relationship Management' | 'Earnings' | 'CRM';

export const AGENT_TEMPLATE_CATEGORIES: AgentTemplateCategory[] = [
  'IR Research',
  'Relationship Management',
  'Earnings',
  'CRM',
];

export const AGENT_TEMPLATES: AgentTemplate[] = [
  // IR Research
  {
    id: 'top_shareholders',
    category: 'IR Research',
    title: 'Institutional Ownership by Investor Profile and Shareholding',
    description: 'Visualize top 10 shareholder data to understand key ownership insights at a glance.',
    prompt: 'Show me a table of my top 10 shareholders with the following columns: Rank, Name, Current Pos (separate 100s by commas), Market Value [$M] (display this in $Millions, no decimals), %OS, Style, Country (display city, country code), E-AUM [M] (equity assets under management, display this in $Millions)',
  },
  {
    id: 'top_shareholders_market',
    category: 'IR Research',
    title: 'Institutional Ownership by Market Value and Strategy',
    description: 'Track your top shareholders over time with insights into metrics like position changes, cost basis, turnover, and location.',
    prompt: 'Show me a table of my top 10 shareholders with columns for (1) Name (2) Shares Held (3) Change in Shares versus Prior Quarter - negative figures in brackets (4) Investor Type (5) Investor Turnover (6) Location (City, Country code) (7) Equity AUM ($B), in dollars and rounded with 0 decimals',
  },
  {
    id: 'shareholder_mix',
    category: 'IR Research',
    title: 'Ownership by Investment Style',
    description: 'Visualize institutional ownership divided by investment styles (e.g., growth, value). A pie chart showing the composition of holdings across styles.',
    prompt: 'Present a pie chart showing the sum of all institutional positions grouped by investment style',
  },
  {
    id: 'shareholder_rotation',
    category: 'IR Research',
    title: 'Peer Analysis: Buy/Sell Activity',
    description: 'Identify shifts in investor sentiment by tracking which investors are moving in or out of your stock and your peers.',
    prompt: 'Show me a table of shareholder data for a peer analysis. Use the following columns: Investor Name, Action (e.g., \'Selling me / Buying peer\', \'Selling peer / Buying me\'), Peer Company, % Change in My Company Position, % Change in Peer Position, Change in holdings (M$), and Last Filing Date',
  },
  {
    id: 'shareholder_cross_ownership',
    category: 'IR Research',
    title: 'Peer Insights: Cross-Ownership & Investment Trends',
    description: 'Visualize cross-ownership in $M across your company and peers — see holdings, changes, style, turnover, and EAUM.',
    prompt: 'Show me a table of the top 10 institutions with the largest holdings in my company, displaying cross-ownership analysis with my peer companies. Use dollar amounts ($M) to represent institutional investments. For each institution, include holdings in our company and each peer, an indicator of position change, investment style, turnover rate, and EAUM. Sort by largest investors in our company and limit results to exactly 10 rows',
  },
  {
    id: 'stock_performance',
    category: 'IR Research',
    title: 'Stock Performance Comparison (YTD)',
    description: 'Track your stock\'s YTD performance against peers using a line chart. Useful for competitive analysis and investor reporting.',
    prompt: 'Present a line chart comparing the year-to-date closing stock prices of my company and my peer companies (retrieve all my peers first) from January 1st to present. Show weekly closing prices for each company to visualize performance trends over time',
  },
  {
    id: 'stock_price_volume',
    category: 'IR Research',
    title: 'Stock Performance and Trading Volume',
    description: 'Visualize stock price trends alongside trading volume with a dual-axis chart, giving a comprehensive view of market activity.',
    prompt: 'Present a stock price and volume chart for my company using data from the last year, grouped by month. Include the current month using the most recent data available.\n\nChart structure:\n- **X-axis**: Date (Month-over-Month), labeled as Jan\'25, Feb\'25, Mar\'25, etc., with up to 12 months starting from the first day of each month.\n- **Y-axis (left)**: Stock Price (in $), represented as a line chart using the **closing price per month**.\n- **Y-axis (right)**: Volume (in 1000s of shares), represented as a bar chart using the **daily volume per month**.\n- Include a legend with clear labels: "Stock Price" for the line and "Volume" for the bars.\n- Ensure the chart has matched points for both price and volume.\n\nRequirements:\n1. Use the last year of data, including the current month.\n2. Ensure the formatting, labels, and transformations are deterministic and reproducible.\n\nOutput:\n- Provide the filtered data used for the chart.\n- Ensure the data includes the closing price and daily volume for each month.',
  },
  {
    id: 'news_topic_analysis',
    category: 'IR Research',
    title: 'Peer News Topic Analysis',
    description: 'Get a curated summary of hot topics from peer news and announcements to stay ahead of market themes.',
    prompt: 'Present a commentary that summarizes the most important topics from the latest news articles about my company and its peer companies. Include a list of the top 5 topics, with a brief description of each',
  },
  {
    id: 'news_sentiment',
    category: 'IR Research',
    title: 'Sentiment Analysis',
    description: 'Analyze recent news to gauge public sentiment about your company. Helps in assessing reputation and market perception.',
    prompt: 'Present a commentary that provides a sentiment analysis on what are people saying about my company in the news',
  },
  {
    id: 'data_analysis',
    category: 'IR Research',
    title: 'Tasks for This Week',
    description: 'Let AI analyze your data and suggest top 5 priority tasks to focus on this week, streamlining your planning process.',
    prompt: 'Perform a full data analysis and generate 5 things I should get done this week',
  },
  {
    id: 'ir_content_performance',
    category: 'IR Research',
    title: 'This Quarter\'s Website Content Performance',
    description: 'Track your IR content effectiveness with KPIs on downloads, web visits, and benchmark comparisons across your sector.',
    prompt: 'Present a KPI agent of my \'Top downloaded file\', the email alert with the highest open rate as \'Highest open rate email\', the email alert with the lowest open rate as \'Lowest open rate email\', and the total page views I received as \'Total page views\', and the page title with the most and least views over the quarter to date as \'Most viewed page\' and \'Least viewed page\'',
  },
  {
    id: 'top_inst_position_changes',
    category: 'IR Research',
    title: 'Top 10 Institutional Holders by Largest Position Change',
    description: 'Present a detailed view of the top 10 institutions with significant position changes, enabling users to quickly assess market movements and investment trends.',
    prompt: 'Display a table of the top 10 institutions holders with the largest absolute \'change\' value with most recent report date including both buyers and sellers. Perform two data calls, one for each. Include 3 columns: (1) Name, (2) change (show actual values with clear +/- signs, not absolute values), (3) Status (buyer for positive changes, seller for negative changes). Sort descending by absolute change (so seller can be higher then buyer). Include all available institutions list.',
  },
  {
    id: 'weekly_page_views_by_url',
    category: 'IR Research',
    title: 'Weekly Page Views by URL (Bar Chart)',
    description: 'Visualize weekly page-view traffic for specific IR website URLs as a bar chart over a 4-week window — useful for tracking engagement on landing pages, earnings, and SEC filings sections.',
    prompt: 'Create a bar chart showing weekly page views for these URLs. Time range is 4 weeks\nhttps://investor.visa.com/\nhttps://investor.visa.com/financial-information/quarterly-earnings/\nhttps://investor.visa.com/SEC-Filings/',
  },

  // Relationship Management
  {
    id: 'activist_overview',
    category: 'Relationship Management',
    title: 'Activist Overview',
    description: 'Track key metrics related to activist investor activity, providing a snapshot of potential governance risks or influences.',
    prompt: 'Present an overview of activist behavior using as KPIs',
  },
  {
    id: 'engaged_investors',
    category: 'Relationship Management',
    title: 'Most Engaged Institutions (YTD)',
    description: 'Identify the institutions that have interacted with your IR content most frequently this year, displayed in a sortable table.',
    prompt: 'Present a table that shows the top 10 most engaged institutions in my company this year sorted by their total engagements in descending order. For each institution, present their \'Total Page Views\', \'Unique Event Views\', \'Email Alert Opens\', and their \'Total Engagements\' for the year to date',
  },

  // Earnings
  {
    id: 'earnings_comparison_trends',
    category: 'Earnings',
    title: 'Peer Earnings: Growth & Innovation',
    description: 'Get a high-level overview of peer performance, comparing key metrics and trends from recent earnings to understand the competitive landscape.',
    prompt: 'Show me a table comparing the most commonly reported metrics across my company and peer company group that investors and analysts care the most about. Add a column for each company and include a row for the date of the earnings call before the metrics',
  },
  {
    id: 'earnings_comparison_financial',
    category: 'Earnings',
    title: 'Peer Earnings: Financial & Strategic Metrics',
    description: 'Analyze recent earnings performance against peers, focusing on key financial metrics to identify strengths and weaknesses.',
    prompt: 'Show me a table that compares key financial metrics for me and my peers',
  },
  {
    id: 'earnings_density',
    category: 'Earnings',
    title: 'Peer Earnings Calendar - Reporting Density',
    description: 'Plan your earnings call around peer activity with a visual calendar showing reporting clusters and quarter-end timing.',
    prompt: 'Show me a calendar that displays the earnings call reporting density of my peers. Each event should be on a day that earnings are being reported and titled as how many companies are reporting that day (ex: You and 4 peers, 3 peers, You). The calendar should also include events indicating quarter-end dates',
  },
  {
    id: 'earnings_summary',
    category: 'Earnings',
    title: 'Peer Earnings: Key Takeaways and Recommendations',
    description: 'Get a high-level summary of your peers\' earnings calls, with key takeaways, sentiment trends, and strategic recommendations for your own call.',
    prompt: 'Show me a commentary that analyzes all of the latest earnings call transcripts of my peers. Display 4 bolded sections: Positive, Negative, Outlook, and Keyword Commentary. Each section should have a maximum of 5 bullet points summarizing key elements from the transcripts. The analysis should be based on management commentary, specific quotes, sentiment, and topics discussed. At the top, list the companies and their tickers. At the bottom, include a Recommendations section advising the IRO on what to expect in their own earnings call and how to approach certain questions based on the analysis. The Positive, Negative, and Outlook sections should consolidate the key points across all transcripts, not separated by company',
  },
  {
    id: 'earnings_qa_topic',
    category: 'Earnings',
    title: 'Earnings Q&A Topic Analysis',
    description: 'Visualize the top topics driving analyst questions in peer earnings calls with a clear, color-coded breakdown.',
    prompt: 'Show me a pie chart displaying the breakdown of \'Primary Q&A Topic Categories\' from earnings call transcripts of my peers (use any available transcript, doesn\'t have to be the latest). The chart should include the following slices: Business Drivers, Supply Chain, Guidance, M&A, International Markets, Cap Ex, Labor, Macro Environment, and Inflation. Each slice should be clearly labeled with its respective percentage. The data fields to use are the analyst asking the question, the question itself, the management response, the company name, and the date of the earnings call. The topic of each question should be determined based on the provided categories',
  },
  {
    id: 'earnings_call_prep',
    category: 'Earnings',
    title: 'Upcoming Earnings Q&A Analysis',
    description: 'Get a curated list of potential questions investors may ask during your next earnings call to ensure you\'re well-prepared.',
    prompt: 'Present a commentary to answer: what questions should I prepare for on my next earnings call?',
  },

  // CRM
  {
    id: 'buyside_sentiment',
    category: 'CRM',
    title: 'Buyside Sentiment',
    description: 'See the top topics investors are talking about in activities since the latest earnings call or in the last 3 months in a double-bar chart showing sentiment and frequency.',
    prompt: 'Build a horizontal bar chart (inverted bar chart) with exactly two bar series. You must paginate through ALL activities in the period and accumulate topic counts and sentiment across pages so the chart reflects the full dataset.\n\nData retrieval (required):\n- Time window: since latest earnings call, or last 3 months if that date cannot be determined.\n- Use the api with filters: dateRange for that window, hasNote: true. Use groupBy that returns one row per activity with note content (e.g. id, title, start.date). Response always includes note content.\n- You must paginate through every page. The API response includes totalCount and "Page X of Y | More pages available". Request page 1, then page 2, 3, ... until you have fetched all pages.\n- Do not build the chart until you have note content from every activity in the period.\n\nPer-page processing:\n- For each page of results, read the note content for each activity.\n- Extract human-readable topics/themes from each note. Include both positive and negative themes.\n- Run IR-specific sentiment analysis. For investor relations the sentiment scale ranges from -100 to 100.\n\nChart structure (required):\n- Type: horizontal bar chart (chart.type: "bar", inverted: true).\n- Two bar series: 1. "Sentiment": one bar per topic, sentiment score -100 to 100. 2. "Activity Count": one bar per topic, count of activities mentioning that topic.\n- xAxis.categories: topic names, ordered by activity count descending.',
  },
  {
    id: 'buyside_meeting_engagement',
    category: 'CRM',
    title: 'Buyside Activity Engagement',
    description: 'Get a quick snapshot of your IR meeting activity with KPI tiles covering total activities, one-on-one count, unique institutions and contacts, and top themes from CRM.',
    prompt: 'Show me a KPI agent that displays engagement metrics from my CRM in tiles: total activities, unique institutions, unique contacts, and notable themes/sentiment, so that I can get a quick "how active is IR?" snapshot and use it for board updates.\n\nData to retrieve:\n- Activity data from CRM; fetch thoroughly using multiple pages if required so that no results are truncated.\n- For the tiles: (1) Total activities last 3 months (all investor activity types). (2) Total activities year to date (calendar year to today). (3) Distinct institutions with at least one activity in last 12 months. (4) Distinct CRM contacts met in last 12 months. (5) From activity notes for last 3 months: extract the most notable positive theme/sentiment. (6) From activity notes for last 3 months: extract the most notable negative theme/sentiment.',
  },
  {
    id: 'upcoming_past_activities',
    category: 'CRM',
    title: 'Upcoming & Past Activities',
    description: 'View your upcoming and recent investor activities from CRM in one table, so you can plan and follow up without leaving the dashboard.',
    prompt: 'Show a table of my Upcoming & Past Activities from CRM.\n\nCRITICAL — Date range:\n- Past: from 2 weeks ago through today (inclusive) sorted by date and limited to 10.\n- Upcoming: from today through 2 weeks ahead (inclusive) sorted by date and limited to 15.\n\nCRITICAL — Data display:\n- You must display every activity returned. No truncation, no omitting results for any reason.\n\nTable columns: Status ("Past" or "Upcoming"), Date & Time, Activity Title, Contact(s), Institution(s), Investment Style, Current Holdings, Notes Summary (max 200 chars). Order: upcoming first, then past.',
  },
  {
    id: 'investor_quarterly_metrics',
    category: 'CRM',
    title: 'Investor Activity Metrics (Quarterly)',
    description: 'A quarter-by-quarter rollup of investor CRM activity for the last 4 calendar quarters.',
    prompt: 'Show me a table of investor CRM Activity metrics for the last 4 calendar quarters (Q1 = Jan–Mar, etc.), current quarter first, then the previous 3 quarters, one row per quarter, most recent first.\n\nData retrieval:\n1) Get the top 50 shareholders by aggregating institutional ownership\n2) Activity count (reliable total): Fetch all activities, aggregating with the quarter\'s date range and grouping by the unique identifier.\n3) Activity details (top-50 only): Fetch all activities (paginating until the date range has been satisfied), filtering attendees by the previously retrieved top 50 shareholders.\n\nTable columns: Quarter | Total activities | Unique institutions met | Top 50 investors met | % outstanding shares met.',
  },
  {
    id: 'activities_vs_position_change',
    category: 'CRM',
    title: 'Activities vs. Position Change',
    description: 'Compare institutional activity volume with position change over the last quarter in a vertical double-bar chart for the top 10 institutions.',
    prompt: 'Show me a vertical double-bar chart comparing CRM activity volume with latest institutional position change for the top 10 institutions I met over the last quarter.\n\nRules:\n- Filter data within the last quarter, starting exactly three months ago.\n- Group the data by institutional attendees only, excluding contacts.\n- Sort institutions by engagement frequency in descending order, left to right.\n- For each institution retrieve its latest position change.\n- Color the position change bar green (#00852C) for positive change, red (#D10000) for negative, and gray (#616F80) for no change.\n- Display activity count on one Y axis and position change on a second Y axis.',
  },
];
