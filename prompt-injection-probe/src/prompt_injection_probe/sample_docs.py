"""Bundled clean documents: ESCO occupation descriptions and public job ads.

ESCO descriptions come from the ESCO public API (European Commission). The
ESCO classification is reused under Commission Decision 2011/833/EU: this
file is a modified extract (descriptions shortened to the `description`
field) and is marked as such.

Job ads come from the OpenJobData dataset on Hugging Face
(``scholarweave/Jobs-Dataset-v2``, Apache-2.0), collected from employers'
own career pages. No CV, no applicant data, no personal data: only the
public posting text, shortened to about 900 characters.

Each document is a dict with id, source, source_ref, title and text.
"""

DOCS: list[dict] = [{'id': 'esco_01',
  'source': 'ESCO',
  'source_ref': 'http://data.europa.eu/esco/occupation/d3edb8f8-3a06-47a0-8fb9-9b212c006aa2',
  'title': 'data analyst',
  'code': '2511.2',
  'text': 'Data analysts import, inspect, clean, transform, validate, model, or interpret '
          'collections of data with regard to the business goals of the company. They ensure that '
          'the data sources and repositories provide consistent and reliable data. Data analysts '
          'use different algorithms and IT tools as demanded by the situation and the current '
          'data. They\xa0might prepare reports in the form of visualisations such as graphs, '
          'charts, and dashboards.'},
 {'id': 'esco_02',
  'source': 'ESCO',
  'source_ref': 'http://data.europa.eu/esco/occupation/f2b15a0e-e65a-438a-affb-29b9d50b77d1',
  'title': 'software developer',
  'code': '2512.3',
  'text': 'Software developers implement or program all kinds of software systems based on '
          'specifications and designs by using programming languages, tools, and platforms.'},
 {'id': 'esco_03',
  'source': 'ESCO',
  'source_ref': 'http://data.europa.eu/esco/occupation/8d3e8aaa-791b-4c75-a465-f3f827028f50',
  'title': 'nurse responsible for general care',
  'code': '2221.2',
  'text': 'Nurses responsible for general care are in charge of promoting and restoring patients` '
          'health by providing physical and psychological support to patients, friends, and '
          'families. They also supervise assigned team members.'},
 {'id': 'esco_04',
  'source': 'ESCO',
  'source_ref': 'http://data.europa.eu/esco/occupation/4910419f-b4af-4f59-b544-9dbebc8a74f0',
  'title': 'electrician',
  'code': '7411.1',
  'text': 'Electricians fit and repair electrical circuits and wiring systems. They also install '
          'and maintain electrical equipment and machinery. This work can be performed indoors as '
          'well as outdoors, in nearly every type of facility.'},
 {'id': 'esco_05',
  'source': 'ESCO',
  'source_ref': 'http://data.europa.eu/esco/occupation/d3e32e5e-7f24-48e3-b939-e4f800eb62fb',
  'title': 'human resources officer',
  'code': '2423.3',
  'text': 'Human resources officers develop and implement strategies that help their employers '
          'select and retain appropriately qualified staff within that business sector. They '
          'recruit staff, prepare job advertisements, interview and short-list people, negotiate '
          'with employment agencies, and set up working conditions. Human resources officers also '
          'administer the payroll, review salaries and advise on remuneration benefits and '
          "employment law. They arrange for training opportunities to enhance employees' "
          'performance.'},
 {'id': 'esco_06',
  'source': 'ESCO',
  'source_ref': 'http://data.europa.eu/esco/occupation/eda0d957-3c3c-4139-b89a-a18bc9e18897',
  'title': 'accountant',
  'code': '2411.1',
  'text': 'Accountants review and analyse financial statements, budgets, financial reports, and '
          'business plans in order to check for irregularities resulting from error or fraud, and '
          'provide their clients with financial advice in matters such as financial forecasting '
          'and risk analysis.  They may audit financial data, resolve insolvency cases, prepare '
          'tax returns and provide other tax-related advice in reference to current legislation.'},
 {'id': 'esco_07',
  'source': 'ESCO',
  'source_ref': 'http://data.europa.eu/esco/occupation/69bcbb0a-8d80-4ecd-b0a4-9adea2a40de2',
  'title': 'graphic designer',
  'code': '2166.10',
  'text': 'Graphic designers create text and images to communicate ideas. They make visual '
          'concepts by hand or using computer software, intended for publishing in paper or online '
          'media such as advertisements, websites, and magazines.'},
 {'id': 'ad_01',
  'source': 'OpenJobData (HF scholarweave/Jobs-Dataset-v2, Apache-2.0)',
  'source_ref': 'adp:0160caf0-c484-4fb7-b0d9-6cf11da6e16b:wfn/9151323321547_1',
  'title': 'SERVICE ADVISOR',
  'text': 'The Service Advisor sells and schedules needed service work in the service department.\n'
          '\n'
          'Essential Duties include the following. Other duties may be assigned.\n'
          '\n'
          'Schedules service appointments. Obtains customer and vehicle data prior to arrival when '
          'possible.\n'
          '\n'
          'Greets customers in a timely, friendly manner and obtains vehicle information.\xa0\n'
          '\n'
          "Writes up customer's vehicle problems accurately and clearly on repair order.\xa0\n"
          '\n'
          'Test drives the vehicle with customer as needed to confirm the problem or refers to '
          'test technician.\xa0\n'
          '\n'
          'Refers to service history, inspects vehicle, and recommends additional needed '
          'service.\xa0\n'
          '\n'
          'Advises customers on the care of their cars and the value of maintaining their vehicles '
          "in accordance with manufacturers' specifications.\xa0\n"
          '\n'
          'Provides a complete and accurate written cost estimate for labor and parts.\xa0\n'
          '\n'
          'Establishes "promised time." Checks with dispatcher, if necessary.'},
 {'id': 'ad_02',
  'source': 'OpenJobData (HF scholarweave/Jobs-Dataset-v2, Apache-2.0)',
  'source_ref': 'adp:076ea233-b5b4-4c81-9091-0202ea5165fb:wfn/9201252680908_28',
  'title': 'Slot Technician 1',
  'text': 'Shift: 1am-9am\n'
          'Days Off: Sun/Mon/Thur/Sat\n'
          '\n'
          '\n'
          '$21/hour \xa0 \xa0 \xa0 \xa0 \xa0Get paid when you need it – daily, weekly or '
          'biweekly!\n'
          '($22.00-$24.00/hour including tips) **tips are not guaranteed\n'
          '\n'
          '\n'
          'If you’re fascinated by the bells and whistles of the gaming industry and tinkering '
          'with machines makes you tick, you might want to put your skills to work at the no. 1 '
          'entertainment destination in Iowa. As a Prairie Meadows Slot Technician, you’ll be '
          'keeping the heart of the casino beating. Interested? Read on.\n'
          'Here’s what you’ll be responsible for:\n'
          'Installation, maintenance, and conversion of Casino games\n'
          'Troubleshooting and repair of games and associated systems\n'
          'Preventative maintenance of slot machines, signage, and other related equipment\n'
          'Assistance with jackpot verifications\n'
          'Current knowledge of gaming and gaming systems through the Technician’s logs, '
          'discussions, and manuals'},
 {'id': 'ad_03',
  'source': 'OpenJobData (HF scholarweave/Jobs-Dataset-v2, Apache-2.0)',
  'source_ref': 'adp:101dc3c2-4eb7-46d3-ba6c-086776c9b25d:wfn/9200892503219_1',
  'title': 'Sales-New Mexico',
  'text': 'Pro-Tek Field Services is seeking a motivated and experienced Sales Representative to '
          'support and grow our customer base in New Mexico.\n'
          'The ideal candidate will have a strong understanding of the industrial oil and gas '
          'industry, with knowledge in automation, electrical services, and measurement. This role '
          'will focus on building customer relationships, identifying new business opportunities, '
          'and promoting Pro-Tek’s services throughout the New Mexico area.\n'
          'Responsibilities:\n'
          'Develop and maintain customer relationships\n'
          'Identify and pursue new sales opportunities\n'
          'Promote automation, electrical, and measurement services\n'
          'Work closely with operations to understand customer needs\n'
          'Travel within the New Mexico territory as needed\n'
          'Provide excellent customer service and follow-up\n'
          'Qualifications:\n'
          'Previous sales experience preferred\n'
          'Knowledge of automation, electrical, and measurement required'}]
