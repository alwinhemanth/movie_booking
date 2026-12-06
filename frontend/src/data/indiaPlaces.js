// Indian states and union territories, each with its main cities and towns, for the
// "Add theatre" form. The lists are not complete: the form also lets the admin type a
// place that is not listed.
export const PLACES_BY_STATE = {
  'Andhra Pradesh': ['Anantapur', 'Chittoor', 'Eluru', 'Guntur', 'Kadapa', 'Kakinada', 'Kurnool', 'Nellore', 'Ongole', 'Rajahmundry', 'Srikakulam', 'Tirupati', 'Vijayawada', 'Visakhapatnam', 'Vizianagaram'],
  'Arunachal Pradesh': ['Itanagar', 'Naharlagun', 'Pasighat', 'Tawang', 'Ziro'],
  Assam: ['Bongaigaon', 'Dibrugarh', 'Guwahati', 'Jorhat', 'Nagaon', 'Silchar', 'Tezpur', 'Tinsukia'],
  Bihar: ['Arrah', 'Begusarai', 'Bhagalpur', 'Bihar Sharif', 'Darbhanga', 'Gaya', 'Muzaffarpur', 'Patna', 'Purnia'],
  Chhattisgarh: ['Bhilai', 'Bilaspur', 'Durg', 'Jagdalpur', 'Korba', 'Raigarh', 'Raipur', 'Rajnandgaon'],
  Goa: ['Mapusa', 'Margao', 'Panaji', 'Ponda', 'Vasco da Gama'],
  Gujarat: ['Ahmedabad', 'Anand', 'Bhavnagar', 'Bhuj', 'Gandhinagar', 'Jamnagar', 'Junagadh', 'Rajkot', 'Surat', 'Vadodara', 'Vapi'],
  Haryana: ['Ambala', 'Faridabad', 'Gurugram', 'Hisar', 'Karnal', 'Panipat', 'Rohtak', 'Sonipat', 'Yamunanagar'],
  'Himachal Pradesh': ['Dharamshala', 'Kullu', 'Mandi', 'Manali', 'Shimla', 'Solan'],
  Jharkhand: ['Bokaro', 'Deoghar', 'Dhanbad', 'Hazaribagh', 'Jamshedpur', 'Ranchi'],
  Karnataka: ['Ballari', 'Belagavi', 'Bengaluru', 'Davanagere', 'Hubballi', 'Kalaburagi', 'Mangaluru', 'Mysuru', 'Shivamogga', 'Tumakuru', 'Udupi', 'Vijayapura'],
  Kerala: ['Alappuzha', 'Kannur', 'Kasaragod', 'Kochi', 'Kollam', 'Kottayam', 'Kozhikode', 'Malappuram', 'Palakkad', 'Pathanamthitta', 'Thiruvananthapuram', 'Thodupuzha', 'Thrissur', 'Wayanad'],
  'Madhya Pradesh': ['Bhopal', 'Dewas', 'Gwalior', 'Indore', 'Jabalpur', 'Ratlam', 'Rewa', 'Sagar', 'Satna', 'Ujjain'],
  Maharashtra: ['Amravati', 'Aurangabad', 'Kolhapur', 'Mumbai', 'Nagpur', 'Nanded', 'Nashik', 'Navi Mumbai', 'Pune', 'Sangli', 'Solapur', 'Thane'],
  Manipur: ['Bishnupur', 'Churachandpur', 'Imphal', 'Thoubal'],
  Meghalaya: ['Jowai', 'Shillong', 'Tura'],
  Mizoram: ['Aizawl', 'Champhai', 'Lunglei'],
  Nagaland: ['Dimapur', 'Kohima', 'Mokokchung'],
  Odisha: ['Balasore', 'Berhampur', 'Bhubaneswar', 'Cuttack', 'Puri', 'Rourkela', 'Sambalpur'],
  Punjab: ['Amritsar', 'Bathinda', 'Jalandhar', 'Ludhiana', 'Mohali', 'Pathankot', 'Patiala'],
  Rajasthan: ['Ajmer', 'Alwar', 'Bharatpur', 'Bikaner', 'Jaipur', 'Jodhpur', 'Kota', 'Sikar', 'Udaipur'],
  Sikkim: ['Gangtok', 'Namchi'],
  'Tamil Nadu': ['Chennai', 'Coimbatore', 'Erode', 'Kanchipuram', 'Madurai', 'Nagercoil', 'Salem', 'Thanjavur', 'Thoothukudi', 'Tiruchirappalli', 'Tirunelveli', 'Tiruppur', 'Vellore'],
  Telangana: ['Hyderabad', 'Karimnagar', 'Khammam', 'Mahbubnagar', 'Nalgonda', 'Nizamabad', 'Secunderabad', 'Warangal'],
  Tripura: ['Agartala', 'Dharmanagar', 'Udaipur'],
  'Uttar Pradesh': ['Agra', 'Aligarh', 'Bareilly', 'Ghaziabad', 'Gorakhpur', 'Jhansi', 'Kanpur', 'Lucknow', 'Mathura', 'Meerut', 'Moradabad', 'Noida', 'Prayagraj', 'Varanasi'],
  Uttarakhand: ['Dehradun', 'Haldwani', 'Haridwar', 'Nainital', 'Rishikesh', 'Roorkee'],
  'West Bengal': ['Asansol', 'Bardhaman', 'Darjeeling', 'Durgapur', 'Howrah', 'Kharagpur', 'Kolkata', 'Malda', 'Siliguri'],
  // Union territories
  'Andaman and Nicobar Islands': ['Port Blair'],
  Chandigarh: ['Chandigarh'],
  'Dadra and Nagar Haveli and Daman and Diu': ['Daman', 'Diu', 'Silvassa'],
  Delhi: ['Delhi', 'New Delhi'],
  'Jammu and Kashmir': ['Anantnag', 'Baramulla', 'Jammu', 'Srinagar', 'Udhampur'],
  Ladakh: ['Kargil', 'Leh'],
  Lakshadweep: ['Kavaratti'],
  Puducherry: ['Karaikal', 'Mahe', 'Puducherry', 'Yanam'],
}

export const STATES = Object.keys(PLACES_BY_STATE).sort((a, b) => a.localeCompare(b))
