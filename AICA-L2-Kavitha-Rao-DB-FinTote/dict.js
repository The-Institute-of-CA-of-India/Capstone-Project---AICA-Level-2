// FinTote. Copyright (c) 2026 Kavitha Rao D B (Mys). MIT License, see LICENSE.
// FinTote built-in word list: expense types only (no brands).
// Structure: Broad > Category > words, with each word's class:
//   E = Essential, O = Optional, L = Luxury (expenses only).
// k = kind: expense | earning | investment. Earnings and investments have no class.
const DICT = {
  "Household": {k:"expense", cats:{
    "Food": {
      E:"food,groceries,grocery,ration,rice,wheat,atta,flour,dal,pulses,lentils,rajma,chana,sugar,salt,oil,cooking oil,ghee,butter,spices,masala,tea,coffee,milk,curd,yogurt,paneer,cheese,eggs,egg,bread,vegetables,veggies,sabzi,fruits,fruit,onion,potato,tomato,meat,chicken,mutton,fish,seafood,provisions,kirana,jaggery,honey,cereal,oats,poha,rava,sooji,besan,maida,noodles,pasta,drinking water,water can,water bottle,mineral water,baby food,formula,tiffin service,mess",
      O:"food order,food delivery,takeaway,take away,snacks,chips,biscuits,chocolate,chocolates,sweets,mithai,ice cream,cold drink,soft drink,juice,packaged food,frozen food,bakery,namkeen,pickle,sauce,ketchup,jam,dry fruits,nuts,quick commerce,instant delivery",
      L:"cake,gourmet,imported food,premium chocolates"},
    "Cleaning & Supplies": {
      E:"detergent,washing powder,soap,dishwash,dish soap,cleaning,cleaning supplies,phenyl,floor cleaner,toilet cleaner,broom,mop,garbage bags,tissue,tissues,toilet paper,napkins,kitchen towel,aluminium foil,cling wrap,matchbox,lighter,mosquito repellent,insect spray,naphthalene,bulb,led bulb,tube light,battery,batteries,cell,extension board,switch,plug,wire,fuse,electrical supplies,laundry,ironing,press,dry cleaning,pest control,diapers,baby wipes,pet food,pet supplies,puja items,pooja,incense,agarbatti,flowers,diya,camphor,kumkum,candles",
      O:"air freshener,room freshener"},
    "Kitchen & Home Items": {
      E:"utensils,vessels,pressure cooker,pan,kadai,tawa,plates,cups,glasses,bottles,lunch box,tiffin,flask,containers,storage box,bucket,mug,hanger,hangers,dustbin,bedsheet,bed sheet,pillow,pillow cover,blanket,quilt,towel,towels,doormat,mattress,household items,kitchen items,lock,keys,umbrella,raincoat,gas stove,gas pipe,stabilizer,inverter battery",
      O:"curtain,curtains,cushion,cushion cover"},
    "Furniture & Appliances": {
      E:"refrigerator,fridge,washing machine,fan,geyser,water purifier,ro,mixer,grinder,mixie,iron box",
      O:"blender,toaster,kettle,induction,vacuum cleaner,cooler,heater,table,chair,bed,shelf,rack",
      L:"microwave,oven,air fryer,tv,television,ac,air conditioner,speaker,furniture,sofa,dining table,wardrobe,dishwasher"},
    "Decor": {
      O:"plants,pots,planter,wall clock,photo frame,festival decoration,lights decoration,rangoli",
      L:"home decor,decor,showpiece,painting,rug,carpet,chandelier,artwork"},
    "Home Help": {
      E:"maid,house help,home help,caregiver,cook,cook salary,driver salary,nanny,babysitter,ayah,day care,daycare,creche,watchman,security guard,servant,domestic help,attendant,nurse at home,elder care",
      O:"gardener,car wash boy,dog walker,pet sitter,part time help"},
    "Repairs": {
      E:"repair,repairs,maintenance,plumber,plumbing,electrician,carpenter,painter,painting work,mason,civil work,leak,leakage,tap,tap repair,pipe repair,appliance repair,ac service,ac repair,fridge repair,washing machine repair,tv repair,mobile repair,phone repair,laptop repair,computer repair,fan repair,mixer repair,geyser repair,inverter service,water purifier service,filter change,ro service,waterproofing,grouting,lock repair,key duplicate,cobbler,service charge"}
  }},
  "Housing & Bills": {k:"expense", cats:{
    "Rent": {E:"rent,house rent,flat rent,room rent,pg,hostel,paying guest,lease,security deposit,advance rent,brokerage,shifting,movers,packers"},
    "Electricity": {E:"electricity,electricity bill,power bill,current bill,eb bill"},
    "Water": {E:"water bill,water,water tanker,sewage"},
    "Gas": {E:"gas,lpg,cylinder,gas cylinder,gas cylinder refill,piped gas,png,gas bill"},
    "Mobile & Internet": {
      E:"mobile bill,phone bill,mobile recharge,recharge,prepaid recharge,postpaid,telephone,landline,internet,broadband,wifi,wi-fi,data pack",
      O:"dth,cable,cable tv,dish tv,tv recharge"},
    "Society Maintenance": {E:"flat maintenance,society maintenance,maintenance charges,apartment maintenance,association fees,garbage fee"},
    "Property Tax": {E:"property tax,house tax,municipal tax"}
  }},
  "Personal": {k:"expense", cats:{
    "Clothing & Footwear": {
      E:"clothes,clothing,dress,shirt,t-shirt,tshirt,top,kurti,kurta,salwar,dupatta,leggings,jeans,trousers,pants,skirt,innerwear,undergarments,bra,lingerie,socks,nightwear,nightdress,uniform,school uniform,shoes,shoe,footwear,sandals,chappal,slippers,sneakers,tailor,stitching,alteration,repair shoes",
      O:"saree,sari,heels,scarf,stole,belt,party wear,ethnic wear",
      L:"designer wear,designer dress,silk saree,branded clothes,branded shoes"},
    "Personal Care": {
      E:"toiletries,toothpaste,toothbrush,shampoo,conditioner,body wash,face wash,hand wash,sanitizer,sanitary pads,pads,sanitary napkins,tampons,menstrual cup,deodorant,razor,shaving,comb,hair oil,coconut oil,moisturizer,sunscreen,lotion,cream,talc,powder,cotton,earbuds,nail cutter,specs,spectacles,glasses frame,contact lenses"},
    "Beauty & Grooming": {
      E:"haircut,hair cut,grooming,threading,waxing",
      O:"cosmetics,makeup,lipstick,kajal,eyeliner,mascara,foundation,compact,nail polish,salon,parlour,parlor,facial,manicure,pedicure,hair colour,hair color",
      L:"perfume,fragrance,spa,massage,hair spa,hair treatment,cosmetic treatment,skin clinic"},
    "Jewellery & Accessories": {
      E:"bag,handbag,purse,wallet,backpack,watch battery",
      O:"bindi,hair accessories,clips,accessories,fashion accessories,watch,artificial jewellery",
      L:"jewellery,jewelry,gold jewellery,earrings,necklace,bangles,ring,chain,anklet,sunglasses,designer bag"},
    "Gadgets": {
      E:"mobile phone,phone,charger,earphones",
      O:"headphones,phone cover,screen guard,toys,toy,hobby,craft supplies,art supplies,personal purchase",
      L:"laptop,tablet,smartwatch,fitness band,camera,gaming,video game,console"}
  }},
  "Commute": {k:"expense", cats:{
    "Fuel": {E:"fuel,petrol,diesel,cng,ev charging,charging"},
    "Public Transport": {E:"metro,train,local train,bus,bus pass,metro card,monthly pass,school van,school bus,ferry"},
    "Cab / Auto": {E:"auto,rickshaw,taxi,cab,ride,bike taxi"},
    "Vehicle Upkeep": {
      E:"toll,fastag,parking,vehicle insurance,car insurance,bike insurance,emission test,puc,pollution check,vehicle service,car service,bike service,tyre,tyres,puncture,engine oil,battery replacement,car battery,vehicle tax,road tax,registration,driving licence,license renewal,challan,traffic fine,helmet",
      O:"car wash,bike accessories,car cover,seat cover",
      L:"car accessories,car decor"}
  }},
  "Health": {k:"expense", cats:{
    "Doctor": {E:"doctor,doctor visit,consultation,clinic,hospital,hospitalisation,hospitalization,dentist,dental,root canal,eye test,eye checkup,optician,physiotherapy,physio,surgery,operation,maternity,gynaecologist,gynecologist,pediatrician,paediatrician,therapy,counselling,counseling,psychiatrist,ambulance,nursing,vaccine,vaccination,dermatologist",
      O:"ayurveda,homeopathy,nutritionist,diet plan"},
    "Medicines": {E:"medicine,medicines,tablets,pharmacy,chemist,syrup,injection,inhaler,bandage,first aid,thermometer,bp machine,glucometer,test strips,medical device,consumables,wheelchair,walker",
      O:"supplements,vitamins,protein powder"},
    "Tests": {E:"lab test,blood test,test,scan,x-ray,xray,mri,ct scan,ultrasound,ecg",
      O:"health check up,health checkup,full body checkup,master checkup"},
    "Fitness": {O:"gym,gym membership,yoga class,yoga,swimming,zumba,fitness class,sports",
      L:"personal trainer"}
  }},
  "Education": {k:"expense", cats:{
    "Fees": {E:"school fees,school fee,tuition fees,tution fees,tuition,tution,college fees,college fee,fees,admission,admission fee,exam fee,exam fees,lab fees,hostel fees,van fees,school transport,school commute,coaching,entrance exam"},
    "Books & Stationery": {E:"books,textbooks,notebooks,note books,stationery,pens,pencils,pen,pencil,geometry box,school bag,school shoes,uniform stitching,project work,school project",
      O:"novel,magazine,magazines,newspaper,newspapers"},
    "Classes & Courses": {E:"school trip",
      O:"extra classes,extra class,music class,dance class,art class,drawing class,swimming class,sports coaching,abacus,language class,online course,course,certification,conference,seminar,workshop,training,webinar,skill course,hobby class"}
  }},
  "Leisure": {k:"expense", cats:{
    "Dining Out": {O:"dining,dining out,restaurant,eating out,lunch out,dinner out,breakfast out,cafe,coffee shop,street food,chaat,party",
      L:"fine dining,drinks,bar,pub"},
    "Entertainment": {O:"movie,movies,cinema,film,theatre,show,event,tickets,museum,zoo,picnic,outing,games,bowling,arcade,ott,streaming,subscription,online subscription,music subscription,video subscription,app subscription,cloud storage,newspaper subscription,magazine subscription",
      L:"concert,club,club membership,amusement park,water park"},
    "Travel & Stay": {O:"trip,travel,train ticket,bus ticket,stay,homestay,luggage,suitcase,sightseeing,guide,souvenir,passport",
      L:"flight,air ticket,hotel,resort,airbnb,visa,forex,vacation,holiday,tour,cruise"},
    "Hobbies": {O:"membership,membership fees,membership fee,annual membership,renewal,library fee,books for leisure"}
  }},
  "Financial": {k:"expense", cats:{
    "Loans & EMI": {E:"emi,loan emi,home loan,car loan,personal loan,education loan,loan,loan repayment,credit card bill,credit card,card payment,interest paid"},
    "Insurance": {E:"health insurance,mediclaim,term insurance,term plan,insurance premium,premium,policy",
      O:"life insurance,lic,general insurance,home insurance,travel insurance"},
    "Bank Charges": {E:"bank charges,bank fee,annual fee,late fee,penalty,processing fee"},
    "Taxes": {E:"gst,tax,income tax,advance tax,tds,stamp duty,ca fee,audit fee,legal fees,lawyer,professional fees"}
  }},
  "Gifts & Giving": {k:"expense", cats:{
    "Gifts": {O:"gift,gifts,birthday gift,wedding gift,anniversary gift,return gift,gift card,shagun,cash gift,festival gifts,diwali gifts",
      L:"expensive gift,gold gift"},
    "Donations": {O:"donation,charity,temple,church,mosque,gurudwara,offering,hundi,dakshina,zakat,tithe,ngo,fundraiser"},
    "Functions": {O:"celebration,wedding,function,ceremony,birthday party,anniversary,baby shower,housewarming",
      L:"destination wedding"}
  }},
  "Others": {k:"expense", cats:{
    "Others": {E:"others,other,misc,miscellaneous,sundry,cash withdrawal,atm,lent,loan given,courier,postage,stamps,photocopy,xerox,printout,printing,notary,documents,id card,aadhaar,pan card,certificate fee",
      O:"tips,tip,lost,fine,bet,shopping,online shopping,impulse buy,sale"}
  }},

  "Earnings": {k:"earning", cats:{
    "Salary": {E:"salary,net salary,pay,paycheck,wages,wage,stipend,bonus,incentive,arrears,overtime,commission,pension,allowance,reimbursement,variable pay,payroll"},
    "Interest & Dividend": {E:"interest,dividend,savings interest,fd interest,rd interest,bond interest,coupon,payout"},
    "Rental Income": {E:"rental income,rent received,tenant,lease income,house rent received,shop rent received"},
    "Capital Gains": {E:"capital gains,capital gain,profit booking,share sale,stock sale,mutual fund redemption,redemption,property sale,gold sale"},
    "Other Income": {E:"other income,freelance,consulting fee received,side income,tuition income,cashback,refund,gift received,prize,lottery,maturity,insurance claim,tax refund,sold item,resale"}
  }},
  "Investment": {k:"investment", cats:{
    "SIP / MF": {E:"sip,mf sip,mutual fund,mf,elss,index fund,lumpsum"},
    "RD": {E:"rd,recurring deposit"},
    "FD": {E:"fd,fixed deposit,term deposit"},
    "Stocks / Bonds": {E:"stocks,shares,equity,bonds,bond,debenture,ipo,etf,sgb,gold bond"},
    "PPF": {E:"ppf,provident fund,vpf,epf,sukanya,ssy,nps,pension fund"},
    "Other Investment": {E:"gold coin,digital gold,chit fund,chit,post office,nsc,kvp,real estate,plot,land,savings scheme,crypto"}
  }}
};
