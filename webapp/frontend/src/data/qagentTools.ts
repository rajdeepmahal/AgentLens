/**
 * QAgent Tool Catalog
 *
 * All available tools from the Q4 AI Partner API, organized by category.
 * Source: platform-ai-partner-api/src/enums/tools/toolName.enum.ts
 */

export interface QAgentTool {
  name: string;
  displayName: string;
  category: string;
}

export const QAGENT_TOOLS: QAgentTool[] = [
  // Standard Tools — Data Retrieval
  { name: 'get_stock_quote', displayName: 'Get Stock Quote', category: 'Market Data' },
  { name: 'get_securities', displayName: 'Get Securities', category: 'Market Data' },
  { name: 'search_securities', displayName: 'Search Securities', category: 'Market Data' },
  { name: 'get_news_headlines', displayName: 'Get News Headlines', category: 'Market Data' },
  { name: 'get_news_details', displayName: 'Get News Details', category: 'Market Data' },
  { name: 'get_events', displayName: 'Get Events', category: 'Earnings' },
  { name: 'get_transcript', displayName: 'Get Transcript', category: 'Earnings' },
  { name: 'get_earnings_workflow', displayName: 'Get Earnings Workflow', category: 'Earnings' },
  { name: 'get_earnings_workflow_step_states', displayName: 'Get Earnings Workflow Step States', category: 'Earnings' },
  { name: 'get_institutional_ownership_aggregate', displayName: 'Get Institutional Ownership', category: 'Ownership' },
  { name: 'get_fund_ownership_aggregate', displayName: 'Get Fund Ownership', category: 'Ownership' },
  { name: 'get_institutional_contacts', displayName: 'Get Institutional Contacts', category: 'Ownership' },
  { name: 'get_institution_or_fund_purchasing_power', displayName: 'Get Purchasing Power', category: 'Ownership' },
  { name: 'get_institutions', displayName: 'Get Institutions', category: 'Ownership' },
  { name: 'search_institutions', displayName: 'Search Institutions', category: 'Ownership' },
  { name: 'search_funds', displayName: 'Search Funds', category: 'Ownership' },
  { name: 'get_peers', displayName: 'Get Peers', category: 'Ownership' },
  { name: 'get_engagements', displayName: 'Get Engagements', category: 'Engagement' },
  { name: 'get_engagement_similarity', displayName: 'Get Engagement Similarity', category: 'Engagement' },
  { name: 'get_contact_email_engagement', displayName: 'Get Contact Email Engagement', category: 'Engagement' },
  { name: 'get_email_activity_aggregate', displayName: 'Get Email Activity', category: 'Engagement' },
  { name: 'get_event_engagement_aggregate', displayName: 'Get Event Engagement', category: 'Engagement' },
  { name: 'get_web_downloads_aggregate', displayName: 'Get Web Downloads', category: 'Engagement' },
  { name: 'get_web_page_views_aggregate', displayName: 'Get Web Page Views', category: 'Engagement' },
  { name: 'get_contact_download_engagement_aggregate', displayName: 'Get Contact Downloads', category: 'Engagement' },
  { name: 'get_contact_event_engagement_aggregate', displayName: 'Get Contact Event Engagement', category: 'Engagement' },
  { name: 'get_contact_page_views_engagement_aggregate', displayName: 'Get Contact Page Views', category: 'Engagement' },

  // CRM — Contacts
  { name: 'search_contacts_desktop', displayName: 'Search Contacts (Desktop)', category: 'CRM' },
  { name: 'search_contacts_platform', displayName: 'Search Contacts (Platform)', category: 'CRM' },
  { name: 'get_contacts_desktop', displayName: 'Get Contacts (Desktop)', category: 'CRM' },
  { name: 'get_contacts_platform', displayName: 'Get Contacts (Platform)', category: 'CRM' },
  { name: 'create_update_contact_desktop', displayName: 'Create/Update Contact (Desktop)', category: 'CRM' },
  { name: 'create_update_contact_platform', displayName: 'Create/Update Contact (Platform)', category: 'CRM' },

  // CRM — Activities
  { name: 'get_activities_aggregate', displayName: 'Get Activities', category: 'CRM' },
  { name: 'get_platform_activities_aggregate', displayName: 'Get Interactions', category: 'CRM' },
  { name: 'create_update_activity', displayName: 'Create/Update Activity', category: 'CRM' },
  { name: 'create_update_platform_activity', displayName: 'Create/Update Interaction', category: 'CRM' },
  { name: 'delete_activity', displayName: 'Delete Activity', category: 'CRM' },

  // CRM — Other
  { name: 'create_update_institution', displayName: 'Create/Update Institution', category: 'CRM' },
  { name: 'create_update_entity_note', displayName: 'Create/Update Entity Note', category: 'CRM' },
  { name: 'get_entity_note', displayName: 'Get Entity Note', category: 'CRM' },
  { name: 'create_update_briefing_book', displayName: 'Create/Update Briefing Book', category: 'CRM' },
  { name: 'create_crm_import_job', displayName: 'Create CRM Import Job', category: 'CRM' },
  { name: 'get_crm_import_job', displayName: 'Get CRM Import Job', category: 'CRM' },
  { name: 'get_file_content', displayName: 'Get File Content', category: 'CRM' },

  // Chat Presentation Tools
  { name: 'present_activity_details_card', displayName: 'Present Activity Card', category: 'Presentation' },
  { name: 'present_canvas', displayName: 'Present Canvas', category: 'Presentation' },
  { name: 'present_choices_to_user', displayName: 'Present Choices', category: 'Presentation' },
  { name: 'present_contact_details_card', displayName: 'Present Contact Card', category: 'Presentation' },
  { name: 'present_widget_builder', displayName: 'Present Widget Builder', category: 'Presentation' },

  // Dashboard Presentation Tools
  { name: 'present_chart', displayName: 'Present Chart', category: 'Dashboard' },
  { name: 'present_data_table', displayName: 'Present Data Table', category: 'Dashboard' },
  { name: 'present_commentary', displayName: 'Present Commentary', category: 'Dashboard' },
  { name: 'present_calendar', displayName: 'Present Calendar', category: 'Dashboard' },
  { name: 'present_kpis', displayName: 'Present KPIs', category: 'Dashboard' },

  // System Tools
  { name: 'calculator', displayName: 'Calculator', category: 'System' },
];

/** Get all unique categories */
export const TOOL_CATEGORIES = [...new Set(QAGENT_TOOLS.map(t => t.category))];

/** Search tools by name or display name */
export function searchTools(query: string): QAgentTool[] {
  if (!query.trim()) return QAGENT_TOOLS;
  const q = query.toLowerCase();
  return QAGENT_TOOLS.filter(t =>
    t.name.toLowerCase().includes(q) ||
    t.displayName.toLowerCase().includes(q) ||
    t.category.toLowerCase().includes(q)
  );
}
