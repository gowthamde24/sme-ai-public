"""First names and family names that are common in India, in Latin letters. The phone says a name that somebody TYPED into the shop's list only when every word of it is one of these (caller_memory.py): the shop also types remarks
there ("Ravi Fraud", "Ravi sugar patient"), and what is not known to be a name is not spoken. Not here on purpose: names that are also a remark or a thing ("Baby", "Honey", "Sweety", "Lucky", "Rose", "Sugar", "Rich")."""

# ruff: noqa: E501
from __future__ import annotations

NAMES = frozenset("""
aarti abdul abhilash abhinav abhishek adithya aditi aditya afreen ahmed aishwarya ajay ajit akash akhil akhila akshay akshara ali alok amala aman amar amarnath ambika amina amit amita amrita amrutha anand ananda anandhi ananya anil anila anirudh anita anitha
anjali anjaneyulu anjum anjana ankit ankita annapurna anupama anuradha anusha anushka apoorva archana arif arjun arti aruna arun arundhati arvind asha ashish ashok ashwin ashwini asif aslam aswini avinash ayesha ayyappa
babu bala balaji balakrishna balu banu basava basavaraj bhanu bharat bharath bharathi bharati bhargav bhargavi bhaskar bhavana bhavani bhavya bhoomika bhuvana bhuvaneshwari bindu brahmaiah chaitanya chaitra chandana chandra chandrakala chandrasekhar chandrashekar charan chetan
chiranjeevi chitra damodar darshan dayanand deepa deepak deepika deepthi devaki devi devika dhanalakshmi dhananjay dhanush dharani dhruv dilip dinesh divakar divya durga eswar eswari farhan farida fatima ganesh ganga gautam gautham gayathri gayatri geetha geetanjali girija girish gita gopal gopi
gopinath govind gowri gowtham guru gurunath hamsa hanumanthu haneef hari haribabu harika harini harish harsha harshitha hema hemalatha hemant hemanth hima himabindu hussain ibrahim imran indira indu irfan ishwar jagadeesh jagan jagannath janaki jansi jaya jayalakshmi jayanthi jayaram jayasree jayashree
jhansi jyothi jyothsna jyoti kalavathi kalpana kalyan kalyani kamal kamala kamalakar kameswari kanaka karan karthik karthika karuna kartik kavita kavitha kavya keerthana keerthi keshav khaja kiran kiranmai kishore komal koteswara krishna krishnaveni kumar kumari kumara kusuma lakshman lakshmi lalita lalitha
latha lata lavanya laxman laxmi leela leelavathi lokesh madan madhav madhavi madhu madhukar madhuri mahalakshmi mahendra mahesh maheshwari malathi malati mallesh mallika mallikarjuna mamatha mamta manasa mangamma manish manisha manikanta manjula manjunath manoj manohar meena meenakshi meera megha mohammad mohammed
mohan mohana mohsin mounika mukesh mukund munni murali murthy nagaraj nagaraju nagalakshmi nagamani nageswara nagendra nalini namratha nanda nandini narasimha narayana narayan naresh narendra narsimha nasreen naveen navya nazia neelam neelima neeraja neha nikhil nikhita nirmala nisha nishanth nitin nithya nitya
omkar padma padmaja padmavathi padmavati pallavi parameshwar parvathi parvati pavan pavani pavithra pooja poojitha poornima prabha prabhakar prabhu pradeep prakash pramod pranav pranitha prasad prasanna prasanth prashant prashanth pratap prathap pratibha prathyusha praveen praveena preethi preeti prem prema premalatha priya priyanka
punith purnima purushotham pushpa pushpalatha radha radhika raghava raghavendra raghu raghunath rahim rahul raj raja rajani rajasekhar rajashekar rajendra rajesh rajeshwari rajeswari raju rajya rakesh ram rama ramachandra ramadevi ramakrishna ramana ramanamma ramesh ramya ranga rangaiah rani ranjith rashmi rasheed rashid ratna ravali
ravi ravindra ravinder reema rehana rekha renu renuka reshma revathi revathy rishi ritu rohan rohini rohit roja roopa rukmini sachin sadhana sai saidulu sailaja salma saleem sameer sameera sampath samyuktha sandeep sandhya sangeeta sangeetha sanjana sanjay sanjeev santhosh santosh santoshi sarala saraswathi saraswati sarada sarath sarita
saritha sarojini saroja sateesh sathish satish satya satyanarayana satyavathi savita savitha savitri seetha seetharam sekhar shabana shabbir shailaja shaik shaheen shankar shanta shantha shanthi sharada sharath sharmila shashi shashikala sheela shekhar shilpa shiva shivani shivaji shobha shravan shravani shreya shruti shubha shweta shyam shyamala siddharth
siddu sindhu sirisha sita sitaram siva sivaji sneha snehalatha sonal soumya sowjanya sowmya sravan sravani sravanthi sreedevi sreedhar sreekanth sreelatha sreenivas sreenivasulu sri sridevi sridhar srikanth srikala srilakshmi srilatha srinath srinivas srinivasa srinivasulu srujana subbaiah subbamma subbarao subhash subramanyam sudarshan sudha sudhakar sudheer
sudhir suguna suhasini sujana sujata sujatha sulochana suma sumalatha suman sumana sumathi sumit sunil sunila sunita sunitha supriya surekha surendra suresh surya susheela sushma suseela swapna swaroop swarna swarupa swathi swati syed tejaswi tejaswini thulasi tirupathi triveni tulasi uday uma umadevi umesh usha vamshi vamsi vani vanitha vanaja
varalakshmi varsha varun vasantha vasanthi vasu vasudeva vasudha veena veerabhadra veeresh venkat venkata venkataiah venkatalakshmi venkatamma venkatarao venkataramana venkatesh venkateswarlu venu venugopal vidya vidyasagar vijay vijaya vijayalakshmi vijayalaxmi vikas vikram vimala vinay vinaya vinod vinoda vinitha vishal vishnu vishwanath viswanath
vivek yadagiri yamini yamuna yashoda yashwanth yogesh yusuf zahir zeenat
achari acharya agarwal ahluwalia arora babu balan banerjee bhat bhatt bose chakraborty chauhan chatterjee chawla cherukuri choudhary chowdary chowdhury das dasari desai deshmukh deshpande dubey garg ghosh gill goel gounder gowda goud gupta guntur hegde iyengar iyer jain jha joshi kapoor kaur khan khanna kulkarni malhotra
mehta menon mishra mistry mudaliar mukherjee murthy nadar naidu naik nair nayak pai pandey pandit parekh patel pathan patil patnaik pillai prajapati rao rathod rathore reddy roy sahu saxena shah sharma sheikh shetty shinde shukla singh sinha solanki somani soni srivastava swamy teja thakur tiwari trivedi varma verma vyas yadav yadava
begum bai
""".split())


def like_a_name(name: str) -> bool:
    """Is every word of it a common name (or one initial beside one)? "Lakshmi Devi", "K. Ramesh": yes. "Ravi Fraud", "Lakshmi Traders", "Ramesh plumber", a name of another part of the world: no."""
    words = [w.casefold() for w in name.replace(".", " ").split()]
    return 1 <= len(words) <= 3 and any(w in NAMES for w in words) and all(w in NAMES or len(w) == 1 and w.isalpha() for w in words)
