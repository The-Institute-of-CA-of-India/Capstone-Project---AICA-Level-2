// City names for a map position, worked out on this computer so that nobody's location is sent anywhere.
// Approximate town centres: name, latitude, longitude. Add a missing town to its state's line.
const LIST = {
  'Tamil Nadu': 'Chennai 13.08 80.27|Tambaram 12.92 80.12|Avadi 13.11 80.10|Chengalpattu 12.69 79.98|Kancheepuram 12.83 79.70|Tiruvallur 13.14 79.91|Sriperumbudur 12.97 79.95|Mamallapuram 12.62 80.19|Vellore 12.92 79.13|Ranipet 12.93 79.33|Arakkonam 13.08 79.67|Tirupattur 12.50 78.57|Ambur 12.79 78.72|Vaniyambadi 12.68 78.62|Tiruvannamalai 12.23 79.07|Villupuram 11.94 79.49|Tindivanam 12.24 79.65|Cuddalore 11.75 79.77|Chidambaram 11.40 79.69|Neyveli 11.54 79.48|Kallakurichi 11.74 78.96|Salem 11.66 78.15|Attur 11.60 78.60|Mettur 11.79 77.80|Dharmapuri 12.13 78.16|Krishnagiri 12.52 78.21|Hosur 12.74 77.83|Namakkal 11.22 78.17|Tiruchengode 11.38 77.89|Erode 11.34 77.72|Gobichettipalayam 11.45 77.44|Tiruppur 11.11 77.34|Dharapuram 10.73 77.52|Coimbatore 11.02 76.96|Pollachi 10.66 77.01|Mettupalayam 11.30 76.94|Udhagamandalam (Ooty) 11.41 76.70|Coonoor 11.35 76.80|Karur 10.96 78.08|Tiruchirappalli 10.79 78.70|Perambalur 11.23 78.88|Ariyalur 11.14 79.08|Thanjavur 10.79 79.14|Kumbakonam 10.96 79.38|Mayiladuthurai 11.10 79.65|Nagapattinam 10.77 79.84|Tiruvarur 10.77 79.64|Pudukkottai 10.38 78.82|Karaikudi 10.07 78.78|Sivaganga 9.85 78.48|Madurai 9.93 78.12|Dindigul 10.37 77.98|Palani 10.45 77.52|Kodaikanal 10.24 77.49|Theni 10.01 77.48|Virudhunagar 9.58 77.96|Sivakasi 9.45 77.80|Rajapalayam 9.45 77.55|Ramanathapuram 9.37 78.83|Rameswaram 9.29 79.31|Thoothukudi 8.76 78.13|Kovilpatti 9.17 77.87|Tirunelveli 8.71 77.76|Tenkasi 8.96 77.31|Nagercoil 8.18 77.41|Kanniyakumari 8.09 77.54',
  Puducherry: 'Puducherry 11.93 79.83|Karaikal 10.93 79.84',
  Kerala: 'Thiruvananthapuram 8.52 76.94|Kollam 8.89 76.61|Alappuzha 9.50 76.34|Kottayam 9.59 76.52|Kochi 9.97 76.28|Thrissur 10.53 76.21|Palakkad 10.79 76.65|Malappuram 11.07 76.07|Kozhikode 11.26 75.78|Kalpetta 11.61 76.08|Kannur 11.87 75.37|Kasaragod 12.50 74.99|Munnar 10.09 77.06',
  Karnataka: 'Bengaluru 12.97 77.59|Mysuru 12.30 76.65|Mangaluru 12.91 74.86|Udupi 13.34 74.75|Hassan 13.01 76.10|Tumakuru 13.34 77.10|Kolar 13.14 78.13|Chitradurga 14.23 76.40|Davanagere 14.47 75.92|Shivamogga 13.93 75.57|Hubballi 15.36 75.12|Belagavi 15.85 74.50|Ballari 15.14 76.92|Vijayapura 16.83 75.71|Kalaburagi 17.33 76.83|Raichur 16.21 77.36|Bidar 17.91 77.52',
  'Andhra Pradesh': 'Tirupati 13.63 79.42|Chittoor 13.22 79.10|Nellore 14.44 79.99|Ongole 15.51 80.05|Guntur 16.31 80.44|Vijayawada 16.51 80.65|Eluru 16.71 81.10|Rajamahendravaram 17.00 81.80|Kakinada 16.99 82.25|Visakhapatnam 17.69 83.22|Vizianagaram 18.11 83.40|Srikakulam 18.30 83.90|Kadapa 14.47 78.82|Anantapur 14.68 77.60|Kurnool 15.83 78.04|Sri City 13.55 80.03',
  Telangana: 'Hyderabad 17.39 78.49|Warangal 17.97 79.59|Karimnagar 18.44 79.13|Nizamabad 18.67 78.09|Khammam 17.25 80.15|Nalgonda 17.05 79.27|Mahabubnagar 16.74 77.99|Adilabad 19.66 78.53',
  Maharashtra: 'Mumbai 19.08 72.88|Thane 19.22 72.98|Navi Mumbai 19.03 73.03|Pune 18.52 73.86|Nashik 20.00 73.79|Nagpur 21.15 79.09|Chhatrapati Sambhajinagar 19.88 75.34|Solapur 17.66 75.91|Kolhapur 16.70 74.24|Satara 17.68 74.00|Sangli 16.85 74.58|Ahilyanagar 19.09 74.74|Jalgaon 21.01 75.56|Amravati 20.93 77.75|Akola 20.71 77.00|Latur 18.40 76.57|Nanded 19.15 77.31|Ratnagiri 16.99 73.31|Chandrapur 19.96 79.30',
  Goa: 'Panaji 15.49 73.83|Margao 15.27 73.96',
  Gujarat: 'Ahmedabad 23.02 72.57|Gandhinagar 23.22 72.65|Vadodara 22.31 73.18|Surat 21.17 72.83|Vapi 20.37 72.91|Bharuch 21.70 72.99|Rajkot 22.30 70.80|Jamnagar 22.47 70.06|Junagadh 21.52 70.46|Bhavnagar 21.76 72.15|Bhuj 23.24 69.67|Mehsana 23.60 72.38',
  Rajasthan: 'Jaipur 26.91 75.79|Jodhpur 26.24 73.02|Udaipur 24.58 73.71|Kota 25.18 75.84|Ajmer 26.45 74.64|Bikaner 28.02 73.31|Alwar 27.55 76.63|Bhilwara 25.35 74.64|Sri Ganganagar 29.91 73.88|Jaisalmer 26.91 70.92',
  Delhi: 'New Delhi 28.61 77.21',
  Haryana: 'Gurugram 28.46 77.03|Faridabad 28.41 77.31|Panipat 29.39 76.97|Karnal 29.69 76.98|Ambala 30.38 76.78|Hisar 29.15 75.72|Rohtak 28.90 76.61',
  Punjab: 'Ludhiana 30.90 75.86|Amritsar 31.63 74.87|Jalandhar 31.33 75.58|Patiala 30.34 76.39|Bathinda 30.21 74.95',
  Chandigarh: 'Chandigarh 30.73 76.78',
  'Himachal Pradesh': 'Shimla 31.10 77.17|Dharamshala 32.22 76.32|Manali 32.24 77.19',
  'Jammu and Kashmir': 'Srinagar 34.08 74.80|Jammu 32.73 74.86', Ladakh: 'Leh 34.16 77.58',
  Uttarakhand: 'Dehradun 30.32 78.03|Haridwar 29.95 78.16|Haldwani 29.22 79.51',
  'Uttar Pradesh': 'Noida 28.57 77.33|Ghaziabad 28.67 77.44|Meerut 28.98 77.71|Agra 27.18 78.01|Mathura 27.49 77.67|Aligarh 27.88 78.08|Bareilly 28.37 79.43|Moradabad 28.84 78.77|Lucknow 26.85 80.95|Kanpur 26.45 80.33|Prayagraj 25.44 81.85|Varanasi 25.32 82.97|Gorakhpur 26.76 83.37|Ayodhya 26.80 82.20|Jhansi 25.45 78.57',
  'Madhya Pradesh': 'Bhopal 23.26 77.41|Indore 22.72 75.86|Ujjain 23.18 75.78|Gwalior 26.22 78.18|Jabalpur 23.18 79.99|Sagar 23.84 78.74|Rewa 24.53 81.30|Satna 24.60 80.83',
  Chhattisgarh: 'Raipur 21.25 81.63|Bhilai 21.19 81.35|Bilaspur 22.08 82.15|Jagdalpur 19.07 82.03',
  Odisha: 'Bhubaneswar 20.30 85.82|Cuttack 20.46 85.88|Puri 19.81 85.83|Rourkela 22.26 84.85|Sambalpur 21.47 83.97|Berhampur 19.31 84.79',
  Jharkhand: 'Ranchi 23.34 85.31|Jamshedpur 22.80 86.20|Dhanbad 23.80 86.43|Bokaro 23.67 86.15',
  Bihar: 'Patna 25.59 85.14|Gaya 24.80 85.00|Muzaffarpur 26.12 85.36|Bhagalpur 25.24 86.98|Darbhanga 26.15 85.90',
  'West Bengal': 'Kolkata 22.57 88.36|Durgapur 23.52 87.31|Asansol 23.68 86.97|Siliguri 26.73 88.40|Kharagpur 22.35 87.23|Malda 25.01 88.14|Darjeeling 27.04 88.26',
  Assam: 'Guwahati 26.14 91.74|Silchar 24.83 92.78|Dibrugarh 27.47 94.91|Jorhat 26.75 94.20|Tezpur 26.65 92.80',
  Meghalaya: 'Shillong 25.58 91.89', Tripura: 'Agartala 23.83 91.29', Manipur: 'Imphal 24.82 93.94', Mizoram: 'Aizawl 23.73 92.72', Nagaland: 'Kohima 25.67 94.11|Dimapur 25.91 93.73', 'Arunachal Pradesh': 'Itanagar 27.08 93.61', Sikkim: 'Gangtok 27.33 88.61',
  'Andaman and Nicobar Islands': 'Port Blair 11.62 92.73',
};
export const CITIES = Object.entries(LIST).flatMap(([state, line]) => line.split('|').map((x) => { const [, name, lat, lng] = x.match(/^(.+) (\S+) (\S+)$/); return { name, state, lat: Number(lat), lng: Number(lng) }; }));

const IN_TOWN = 12, FAR = 60; // kilometres
/** "Chennai, Tamil Nadu", "Near Karur, Tamil Nadu", or null when no listed town is close enough to say. */
export function cityAt(lat, lng) {
  if (lat == null || lng == null) return null;
  const r = Math.PI / 180;
  let best, least = Infinity;
  for (const c of CITIES) {
    const km = 6371 * Math.hypot((c.lat - lat) * r, (c.lng - lng) * r * Math.cos(lat * r)); // flat-earth distance is ample at this range
    if (km < least) { least = km; best = c; }
  }
  if (least > FAR) return null;
  const label = best.name === best.state ? best.name : `${best.name}, ${best.state}`;
  return least <= IN_TOWN ? label : `Near ${label}`;
}
