/**
 * Broad sectors, worked out from the industry each stock already has. The groups follow
 * Yahoo's, except that banks and insurers are kept apart from other financial companies,
 * because MOSEE values each of them differently.
 */

export const UNKNOWN = 'Unknown'

const SECTORS: Record<string, string[]> = {
  Banks: ['Banks - Diversified', 'Banks - Regional'],
  Insurance: [
    'Insurance - Diversified', 'Insurance - Life', 'Insurance - Property & Casualty',
    'Insurance - Reinsurance', 'Insurance - Specialty', 'Insurance Brokers',
  ],
  'Other Financial': [
    'Asset Management', 'Capital Markets', 'Credit Services', 'Financial Conglomerates',
    'Financial Data & Stock Exchanges', 'Mortgage Finance', 'Shell Companies',
  ],
  Technology: [
    'Communication Equipment', 'Computer Hardware', 'Consumer Electronics', 'Electronic Components',
    'Electronics & Computer Distribution', 'Information Technology Services', 'Scientific & Technical Instruments',
    'Semiconductor Equipment & Materials', 'Semiconductors', 'Software - Application', 'Software - Infrastructure', 'Solar',
  ],
  'Media & Telecom': [
    'Advertising Agencies', 'Broadcasting', 'Electronic Gaming & Multimedia', 'Entertainment',
    'Internet Content & Information', 'Publishing', 'Telecom Services',
  ],
  Healthcare: [
    'Biotechnology', 'Diagnostics & Research', 'Drug Manufacturers - General', 'Drug Manufacturers - Specialty & Generic',
    'Health Information Services', 'Healthcare Plans', 'Medical Care Facilities', 'Medical Devices',
    'Medical Distribution', 'Medical Instruments & Supplies', 'Pharmaceutical Retailers',
  ],
  Energy: [
    'Oil & Gas Drilling', 'Oil & Gas E&P', 'Oil & Gas Equipment & Services', 'Oil & Gas Integrated',
    'Oil & Gas Midstream', 'Oil & Gas Refining & Marketing', 'Thermal Coal', 'Uranium',
  ],
  'Materials & Mining': [
    'Agricultural Inputs', 'Aluminum', 'Building Materials', 'Chemicals', 'Coking Coal', 'Copper', 'Gold',
    'Lumber & Wood Production', 'Other Industrial Metals & Mining', 'Other Precious Metals & Mining',
    'Paper & Paper Products', 'Silver', 'Specialty Chemicals', 'Steel',
  ],
  Industrials: [
    'Aerospace & Defense', 'Airlines', 'Airports & Air Services', 'Building Products & Equipment',
    'Business Equipment & Supplies', 'Conglomerates', 'Consulting Services', 'Electrical Equipment & Parts',
    'Engineering & Construction', 'Farm & Heavy Construction Machinery', 'Industrial Distribution',
    'Infrastructure Operations', 'Integrated Freight & Logistics', 'Marine Shipping', 'Metal Fabrication',
    'Pollution & Treatment Controls', 'Railroads', 'Rental & Leasing Services', 'Security & Protection Services',
    'Specialty Business Services', 'Specialty Industrial Machinery', 'Staffing & Employment Services',
    'Tools & Accessories', 'Trucking', 'Waste Management',
  ],
  'Everyday Consumer': [
    'Beverages - Brewers', 'Beverages - Non-Alcoholic', 'Beverages - Wineries & Distilleries', 'Confectioners',
    'Discount Stores', 'Education & Training Services', 'Farm Products', 'Food Distribution', 'Grocery Stores',
    'Household & Personal Products', 'Packaged Foods', 'Tobacco',
  ],
  'Consumer & Leisure': [
    'Apparel Manufacturing', 'Apparel Retail', 'Auto & Truck Dealerships', 'Auto Manufacturers', 'Auto Parts',
    'Department Stores', 'Footwear & Accessories', 'Furnishings, Fixtures & Appliances', 'Gambling',
    'Home Improvement Retail', 'Internet Retail', 'Leisure', 'Lodging', 'Luxury Goods', 'Packaging & Containers',
    'Personal Services', 'Recreational Vehicles', 'Residential Construction', 'Resorts & Casinos', 'Restaurants',
    'Specialty Retail', 'Textile Manufacturing', 'Travel Services',
  ],
  Property: [
    'REIT - Diversified', 'REIT - Healthcare Facilities', 'REIT - Hotel & Motel', 'REIT - Industrial', 'REIT - Mortgage',
    'REIT - Office', 'REIT - Residential', 'REIT - Retail', 'REIT - Specialty', 'Real Estate - Development',
    'Real Estate - Diversified', 'Real Estate Services',
  ],
  Utilities: [
    'Utilities - Diversified', 'Utilities - Independent Power Producers', 'Utilities - Regulated Electric',
    'Utilities - Regulated Gas', 'Utilities - Regulated Water', 'Utilities - Renewable',
  ],
}

const SECTOR_OF = new Map(Object.entries(SECTORS).flatMap(([sector, industries]) =>
  industries.map(industry => [industry, sector] as const)))

/** An industry MOSEE has no group for is Unknown, never guessed. */
export function sectorOf(industry: string | null): string {
  return SECTOR_OF.get(industry ?? '') ?? UNKNOWN
}

/** Some stocks are stored with the text "NaN" or "N/A" where a fact is missing. */
export function known(value: string | null): string {
  return !value || value === 'NaN' || value === 'N/A' ? UNKNOWN : value
}
